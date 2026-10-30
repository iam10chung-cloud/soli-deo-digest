"""RSS collection and article-body extraction.

Two things here are non-obvious and worth reading before changing:

1. **Google News redirect URLs.** A Google News <link> is not the publisher's
   URL — it is a `news.google.com/rss/articles/CBMi...` redirect. We keep it as
   the clickable link (it resolves correctly in a browser) but we ALSO record a
   normalised fingerprint so the same story from a different redirect is caught
   by dedupe.

2. **Title suffixes.** Google News appends ` - 출처매체` to every title. If you
   don't strip it, the same story published by two outlets produces two
   different titles and dedupe fails. `clean_title()` handles this.
"""

from __future__ import annotations

import concurrent.futures as cf
import html
import re
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Iterable

import feedparser
import requests

from .sources import Source

UA = "Mozilla/5.0 (compatible; LifeAndDigest/1.0; +https://github.com/)"
HEADERS = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}

# how old an item may be and still be considered (hard ceiling, before the
# per-query `when:` window does its own narrowing)
MAX_AGE_DAYS = 35


@dataclass
class Article:
    title: str
    link: str
    source_name: str
    source_key: str
    source_kind: str
    base_score: float
    published: datetime | None = None
    summary_raw: str = ""
    body: str = ""
    # publisher domain parsed from <source url="...">. Google News items link
    # through a redirect, so this is the only reliable way to tell the reader
    # (and us) which outlet a story actually came from.
    source_domain: str = ""
    # filled in later
    topic: str = ""
    tone_score: float = 0.0
    tone_verdict: str = "keep"
    tone_reasons: list[str] = field(default_factory=list)
    korean_title: str = ""      # the title chosen for the web slot
    title_variants: dict = field(default_factory=dict)   # long / medium / short
    digest_note: str = ""

    @property
    def title_key(self) -> str:
        return clean_title(self.title)

    @property
    def age_days(self) -> float:
        if not self.published:
            return 999.0
        now = datetime.now(timezone.utc)
        pub = self.published
        if pub.tzinfo is None:
            pub = pub.replace(tzinfo=timezone.utc)
        return (now - pub).total_seconds() / 86400.0

    def as_dict(self) -> dict:
        return {
            "title": self.title,
            "korean_title": self.korean_title or self.title,
            "title_variants": self.title_variants,
            "link": self.link,
            "source": self.source_name,
            "source_domain": self.source_domain,
            "source_key": self.source_key,
            "source_kind": self.source_kind,
            "published": self.published.isoformat() if self.published else None,
            "topic": self.topic,
            "summary": self.digest_note or self.summary_raw,
            "tone_score": round(self.tone_score, 2),
            "tone_verdict": self.tone_verdict,
        }


# ---------------------------------------------------------------------------
# text helpers
# ---------------------------------------------------------------------------

# Google News appends " - 매체명" / " | 매체명" to titles.
# The gap before the separator must be whitespace-only ([ \u00a0]+): a quoted
# headline ends with a closing quote before that space, and a looser pattern let
# the quote be absorbed into the separator, producing `길게 안 가도 떠난다"…`
# with a stranded leading quote.
_SUFFIX_RE = re.compile(r"[\s\u00a0]+[-\u2013\u2014|][\s\u00a0]*[^-\u2013\u2014|]{1,30}$")
_HTML_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
# bracketed desk prefixes: [기획] [르포] [단독] [포토] ... and long ones such as
# [2026 블루리본 컨설턴트 인터뷰-최연소 남자]. The character cap only exists to
# avoid eating a whole headline that happens to start with a bracket pair.
_PREFIX_RE = re.compile(r"^\s*[\[【][^\]】]{1,40}[\]】]\s*(?=[^\s])")


def clean_title(raw: str) -> str:
    """Strip source suffix, desk prefixes and whitespace from a headline."""
    t = html.unescape(_HTML_RE.sub("", raw or "")).strip()
    # repeatedly strip suffix — Google sometimes double-appends
    for _ in range(2):
        t = _SUFFIX_RE.sub("", t).strip()
    t = _PREFIX_RE.sub("", t).strip()
    return _WS_RE.sub(" ", t)


def normalize_for_dedupe(text: str) -> str:
    """Aggressive normalisation used only for similarity comparison."""
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = re.sub(r"[^0-9a-z가-힣]+", "", t)
    return t


def strip_html(raw: str) -> str:
    t = _HTML_RE.sub(" ", raw or "")
    t = html.unescape(t)
    return _WS_RE.sub(" ", t).strip()


def parse_date(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        val = entry.get(key)
        if val:
            try:
                return datetime(*val[:6], tzinfo=timezone.utc)
            except (TypeError, ValueError):
                pass
    return None


# ---------------------------------------------------------------------------
# fetching
# ---------------------------------------------------------------------------

def fetch_source(src: Source, timeout: int = 20) -> list[Article]:
    """Fetch one feed and return its articles (unfiltered)."""
    try:
        resp = requests.get(src.url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
    except Exception:
        return []

    parsed = feedparser.parse(resp.content)
    out: list[Article] = []

    for entry in parsed.entries or []:
        title_raw = entry.get("title", "")
        link = entry.get("link", "")
        if not title_raw or not link:
            continue

        published = parse_date(entry)
        summary_raw = strip_html(entry.get("summary", "") or entry.get("description", ""))

        # <source url="http://www.newslinejeju.com">newslinejeju.com</source>
        # feedparser puts this on entry.source as a FeedParserDict — which does
        # NOT subclass dict, so an isinstance(dict) guard silently skips it.
        # Check for the attribute instead.
        domain = ""
        src_obj = entry.get("source")
        if src_obj is not None:
            getter = getattr(src_obj, "get", None)
            if callable(getter):
                domain = (getter("href") or getter("title") or "").strip()
        if not domain:
            # fall back to the raw description, which embeds the same tag
            raw_desc = entry.get("summary", "") or entry.get("description", "")
            m = re.search(r'<source[^>]*url="([^"]+)"', raw_desc)
            domain = m.group(1) if m else ""
        domain = re.sub(r"^https?://", "", domain).split("/")[0].lower()
        domain = domain[4:] if domain.startswith("www.") else domain

        out.append(
            Article(
                title=title_raw,
                link=link,
                source_name=src.name,
                source_key=src.key,
                source_kind=src.kind,
                base_score=src.base_score,
                published=published,
                summary_raw=summary_raw[:1200],
                source_domain=domain,
            )
        )
    return out


def collect(sources: Iterable[Source], workers: int = 8) -> list[Article]:
    """Fetch all sources concurrently. Never raises — a dead feed is just zero."""
    sources = list(sources)
    collected: list[Article] = []
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        for batch in pool.map(fetch_source, sources):
            collected.extend(batch)

    # hard age ceiling
    fresh = [a for a in collected if a.age_days <= MAX_AGE_DAYS]
    # newest first
    fresh.sort(key=lambda a: a.published or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return fresh


# ---------------------------------------------------------------------------
# body extraction (optional — many feeds carry enough in the summary)
# ---------------------------------------------------------------------------

# Elements that never contain article prose.
_STRIP_SELECTORS = ("script", "style", "nav", "aside", "footer", "header",
                    "form", "figure", "figcaption", "iframe", "noscript")

_PROSE_HINTS = ("article", "content", "post", "entry", "story", "body")


def fetch_body(url: str, timeout: int = 12) -> str:
    """Best-effort article body. Returns '' on any failure.

    We deliberately do NOT try to be a general-purpose readability parser.
    If extraction fails, the caller falls back to the feed summary, which is
    usually good enough for a 2-sentence magazine note.
    """
    if not url or "news.google.com" in url:
        # Google News redirects require following a JS redirect chain; the
        # feed summary is enough and this keeps us polite.
        return ""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return ""

    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        if "html" not in resp.headers.get("Content-Type", ""):
            return ""
        soup = BeautifulSoup(resp.content, "html.parser")
    except Exception:
        return ""

    for sel in _STRIP_SELECTORS:
        for tag in soup.find_all(sel):
            tag.decompose()

    # Prefer a container whose class/id looks like prose, else <article>, else body.
    node = None
    for hint in _PROSE_HINTS:
        candidate = soup.find(attrs={"class": re.compile(hint, re.I)})
        if candidate and len(candidate.get_text(strip=True)) > 400:
            node = candidate
            break
    if node is None:
        node = soup.find("article") or soup.body or soup

    paragraphs = [p.get_text(" ", strip=True) for p in node.find_all("p")]
    text = " ".join(p for p in paragraphs if len(p) > 30)
    if len(text) < 200:
        text = node.get_text(" ", strip=True)

    text = _WS_RE.sub(" ", text)
    return text[:6000]
