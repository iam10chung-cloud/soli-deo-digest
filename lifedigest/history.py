"""Dedupe across time — the failure mode that kills weekly digests.

If you send the same story every Thursday, the reader stops opening the email.
Three layers, cheapest first:

1. **URL** — exact normalised URL. Catches the same link twice in one run.
2. **Headline similarity** — catches the same story syndicated by several
   outlets (very common with Google News: one story, six mastheads).
3. **History** — `.state/seen.json`, rolled over 90 days. Catches the story
   that resurfaces next week under a slightly different headline.

Why bigram containment and not SequenceMatcher
-----------------------------------------------
Syndication reorders headlines. Real pair seen in testing:

    A: "길은 나를 비우고 채웠다"…안산 '대동서적' 최창규 대표 걷기 에세이 출간
    B: 최창규 대동서적 대표, 에세이 '길은 나를 비우고 다시 채웠다' 발간

    SequenceMatcher ratio .... 0.407   (missed — ordering dominates)
    bigram Jaccard .......... 0.486   (missed)
    bigram containment ...... 0.680   (caught)

SequenceMatcher is an edit-distance-like ratio and is destroyed by word order.
Containment (shared bigrams / smaller set size) is what actually works here,
because the two headlines share a solid block of the same words in a different
arrangement. That is why this file computes bigrams by hand.

History file shape
------------------
    {
      "version": 1,
      "entries": [
        {"key": "<normalised title>", "title": "...", "link": "...",
         "issue": "2026-10-23", "seen": "2026-10-23T20:00:00+00:00"}
      ]
    }
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone

from .collect import Article, normalize_for_dedupe

SIMILARITY_THRESHOLD = 0.62    # bigram containment — see module docstring
HISTORY_TTL_DAYS = 90
DEFAULT_STATE_DIR = ".state"


def bigrams(text: str) -> set[str]:
    """Character bigrams of a normalised string. Cheap and order-tolerant."""
    s = normalize_for_dedupe(text)
    if len(s) < 2:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def similar(a: str, b: str, threshold: float = SIMILARITY_THRESHOLD) -> bool:
    """True if two headlines are the same story.

    Uses bigram containment — shared bigrams divided by the SMALLER set. That
    asymmetry is deliberate: a short headline should still match a long one that
    contains it, which is exactly the syndication pattern we see in the wild.
    """
    nba, nbb = bigrams(a), bigrams(b)
    if not nba or not nbb:
        return False
    shared = len(nba & nbb)
    return (shared / min(len(nba), len(nbb))) >= threshold


def _norm_url(url: str) -> str:
    """Strip tracking params and trailing slashes so the same page matches."""
    if not url:
        return ""
    u = url.split("#")[0]
    u = re.sub(r"[?&](utm_[^=&]+|fbclid|gclid|ocid|ref|source)=[^&]*", "", u)
    u = u.rstrip("/?")
    return u.lower()


class History:
    def __init__(self, state_dir: str = DEFAULT_STATE_DIR):
        self.state_dir = state_dir
        self.path = os.path.join(state_dir, "seen.json")
        self.entries: list[dict] = []
        self._load()

    # -- persistence -------------------------------------------------------
    def _load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            self.entries = data.get("entries", [])
        except (FileNotFoundError, json.JSONDecodeError):
            self.entries = []
        self._prune()

    def _prune(self) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=HISTORY_TTL_DAYS)
        kept = []
        for e in self.entries:
            try:
                seen = datetime.fromisoformat(e.get("seen", ""))
                if seen.tzinfo is None:
                    seen = seen.replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                continue
            if seen >= cutoff:
                kept.append(e)
        self.entries = kept

    def save(self) -> None:
        os.makedirs(self.state_dir, exist_ok=True)
        payload = {"version": 1, "entries": self.entries}
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)

    # -- queries -----------------------------------------------------------
    def _keys(self) -> list[str]:
        return [e.get("key", "") for e in self.entries if e.get("key")]

    def is_seen(self, title: str, threshold: float = SIMILARITY_THRESHOLD) -> bool:
        for past in self._keys():
            if 0 < len(past) <= 2:
                continue
            if similar(past, title, threshold):
                return True
        return False

    def remember(self, articles: list[Article], issue_date: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        for a in articles:
            self.entries.append({
                "key": normalize_for_dedupe(a.title_key),
                "title": a.title_key,
                "link": a.link,
                "source": a.source_name,
                "topic": a.topic,
                "issue": issue_date,
                "seen": now,
            })

    def recent_titles(self, days: int = 21) -> list[str]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        out = []
        for e in self.entries:
            try:
                seen = datetime.fromisoformat(e.get("seen", ""))
                if seen.tzinfo is None:
                    seen = seen.replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                continue
            if seen >= cutoff:
                out.append(e.get("title", ""))
        return out


def dedupe(articles: list[Article], history: History | None = None,
           check_history: bool = True) -> tuple[list[Article], list[tuple[Article, str]]]:
    """Remove duplicates. Returns (unique, [(removed, reason), ...])."""
    seen_urls: set[str] = set()
    unique: list[Article] = []
    removed: list[tuple[Article, str]] = []

    for a in articles:
        url_key = _norm_url(a.link)
        if url_key and url_key in seen_urls:
            removed.append((a, "url"))
            continue

        # compare against everything already accepted in this run
        if any(similar(b.title_key, a.title_key) for b in unique):
            removed.append((a, "syndicated"))
            continue

        if check_history and history is not None and history.is_seen(a.title_key):
            removed.append((a, "already_sent"))
            continue

        seen_urls.add(url_key)
        unique.append(a)

    return unique, removed


def pick_issue(articles: list[Article], limit: int = 8) -> list[Article]:
    """Choose the final set, balancing the two beats and capping any one topic.

    A magazine issue is a *mix*. Without caps, whichever query returns most
    wins and the issue becomes eight variations of the same story.

    Three caps, applied in order of strictness:
      - per topic: max 2  (no 나주 special issue)
      - per source: max 2 (no single publication dominating — a real failure
                            observed in testing: 4 of 8 came from one blog feed)
      - per beat:   max 5 (Lifestyle vs Leisure both represented)

    Each cap is relaxed progressively if the issue would otherwise come up short,
    because a thin issue is worse than a slightly imbalanced one.
    """
    lifestyle_topics = {"sleep", "food", "move", "mind", "skin"}
    leisure_topics = {"domestic", "abroad", "outdoor", "stay", "craft"}

    keep = [a for a in articles if a.tone_verdict == "keep"]
    hold = [a for a in articles if a.tone_verdict == "hold"]

    # A direct publication feed can supply a real photograph; a Google News
    # aggregation row cannot (it never exposes the publisher's og:image). A
    # magazine leads with pictures, so give direct-feed stories a modest bump.
    # Small on purpose: this reorders near-ties rather than overriding quality.
    def rank(a):
        bump = 0.55 if getattr(a, "source_kind", "") == "feed" else 0.0
        return a.tone_score + bump

    pool = sorted(keep, key=rank, reverse=True) + \
           sorted(hold, key=rank, reverse=True)

    chosen: list[Article] = []

    def counts() -> tuple[dict[str, int], dict[str, int]]:
        topics: dict[str, int] = {}
        sources: dict[str, int] = {}
        for a in chosen:
            topics[a.topic] = topics.get(a.topic, 0) + 1
            sources[a.source_name] = sources.get(a.source_name, 0) + 1
        return topics, sources

    def add(a: Article) -> None:
        chosen.append(a)

    # Pass 1 — strict. Both beats seeded, tight caps.
    for beat in (lifestyle_topics, leisure_topics):
        for a in pool:
            if a in chosen:
                continue
            topics, sources = counts()
            if a.topic not in beat:
                continue
            if topics.get(a.topic, 0) >= 2 or sources.get(a.source_name, 0) >= 2:
                continue
            add(a)
            if sum(1 for x in chosen if x.topic in beat) >= 3:
                break

    for max_topic, max_source in ((2, 2), (3, 3), (99, 99)):
        for a in pool:
            if len(chosen) >= limit:
                break
            if a in chosen:
                continue
            topics, sources = counts()
            if topics.get(a.topic, 0) >= max_topic:
                continue
            if sources.get(a.source_name, 0) >= max_source:
                continue
            if a.topic in lifestyle_topics and \
               sum(1 for x in chosen if x.topic in lifestyle_topics) >= max(3, limit - 3):
                continue
            if a.topic in leisure_topics and \
               sum(1 for x in chosen if x.topic in leisure_topics) >= max(3, limit - 3):
                continue
            add(a)
        if len(chosen) >= limit:
            break

    # Guarantee a couple of direct-feed stories when any exist, so the issue
    # has original photography and is not entirely aggregated wire copy.
    feed_pool = [a for a in pool if getattr(a, "source_kind", "") == "feed"]
    want_feed = min(2, len(feed_pool))
    have_feed = sum(1 for a in chosen if getattr(a, "source_kind", "") == "feed")
    for a in feed_pool:
        if have_feed >= want_feed:
            break
        if a in chosen:
            continue
        # replace the weakest wire-copy pick rather than growing the issue
        wire = [x for x in chosen if getattr(x, "source_kind", "") != "feed"]
        if len(chosen) >= limit and wire:
            drop = min(wire, key=lambda x: x.tone_score)
            chosen.remove(drop)
        chosen.append(a)
        have_feed += 1

    # Final safety net — never send a short issue just to honour a cap.
    for a in pool:
        if len(chosen) >= limit:
            break
        if a not in chosen:
            add(a)

    return chosen[:limit]
