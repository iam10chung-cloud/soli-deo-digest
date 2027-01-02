#!/usr/bin/env python3
"""draft_flow — 발행 전 편집 패스 (2단계 발행).

자동 발행을 '뽑기'와 '내보내기'로 나눈다.

    python draft_flow.py --save        # 1단계: 수집·선별만 — draft/issue.json + draft/titles.txt
                                       #        (스케줄이 자동으로 돌린다. 발송 없음)
    python draft_flow.py --publish     # 2단계: 초안을 읽고 → titles.txt·cover.txt 반영 → 발송
                                       #        (Actions 에서 수동 실행)

편집 흐름:
    1. 스케줄이 초안을 만들어 저장소에 커밋한다.
    2. GitHub 에서 draft/titles.txt 를 연다:
       - `NN| 제목` 의 제목을 고치면 그 제목으로 발행된다.
       - 싣지 않을 기사는 그 줄을 통째로 지우거나 맨 앞에 `#` 을 붙인다.
       - (안전장치: 모든 줄을 실수로 지우면 원래 초안을 전부 유지한다.)
    3. cover.txt 에서 표지 문구(`|` 로 줄바꿈), 사진(`photo:`),
       커버스토리 번호(`lead: NN`, 삭제 전 원래 번호 기준)를 고칠 수 있다.
    4. Actions → Run workflow → stage: publish → 발송 및 웹 매거진 갱신.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

# 공개 GitHub Pages 주소 (이메일의 '웹 매거진으로 보기' 링크에 사용)
SITE_BASE_URL = "https://iam10chung-cloud.github.io/soli-deo-digest/"

# Article → JSON → Article. dataclass 의 모든 문자열/숫자 필드를 오갈 수 있게.
_ART_SIMPLE = (
    "title", "link", "source_name", "source_key", "source_kind",
    "base_score", "summary_raw", "body", "source_domain",
    "topic", "tone_score", "tone_verdict", "digest_note",
)


def _say(quiet, *a):
    if not quiet:
        print(*a, flush=True)


def _clean_line(text: str) -> str:
    cleaned = re.sub(r"\s*\|\s*", " ", text or "")
    return re.sub(r"\s{2,}", " ", cleaned).strip()


# ─────────────────────────────────────────────────────────────
# 1단계 — 초안 저장
# ─────────────────────────────────────────────────────────────
def draft_save(args) -> int:
    from lifedigest import collect as collect_mod
    from lifedigest import history as history_mod
    from lifedigest import tone as tone_mod
    from lifedigest.sources import load_concept, sources_for

    quiet = getattr(args, "quiet", False)
    started = datetime.now(KST)
    cinfo = load_concept()
    if cinfo["concept"]:
        _say(quiet, f"컨셉  \"{cinfo['concept']}\"  (검색어 {len(cinfo['queries'])}개)")

    sources = sources_for(args.sources.split(",") if args.sources else None)
    raw = collect_mod.collect(sources)
    _say(quiet, f"수집  {len(raw)}건  [{datetime.now(KST):%H:%M:%S}]")

    # 커뮤니티·블로그·SNS 출처 제외
    _UGC_HOSTS = (
        "pann.nate.com", "cafe.naver.com", "m.cafe.naver.com",
        "kin.naver.com", "dcinside.com", "theqoo.net", "instiz.net",
        "m.cafe.daum.net", "samjohn.com", "coolenjoy.com",
        "tistory.com", "blog.naver.com", "m.blog.naver.com",
        "note.com", "vietnam.vn", "instagram.com", "threads.net",
        "facebook.com", "tiktok.com", "youtube.com",
    )
    _UGC_TITLE_RE = re.compile(
        r"(?:\s*[-–—|]\s*(?:instagram|threads|facebook|tiktok|youtube|"
        r"티스토리|tistory|블로그|네이버\s*블로그|note|daum|다음)\s*$)",
        re.I,
    )

    def _is_ugc(a):
        hay = ((getattr(a, "source_domain", "") or "") + " " +
               (getattr(a, "link", "") or "")).lower()
        if any(h in hay for h in _UGC_HOSTS):
            return True
        return bool(_UGC_TITLE_RE.search((getattr(a, "title", "") or "").strip()))

    _ugc = [a for a in raw if _is_ugc(a)]
    raw = [a for a in raw if not _is_ugc(a)]
    if _ugc:
        _say(quiet, f"커뮤니티·블로그 제외  {len(_ugc)}건  "
                    f"({', '.join((getattr(a, 'source_domain', '') or '?') for a in _ugc[:3])})")

    # 오래된 구기사(30일 초과) 차단 — RSS pubDate 및 URL 연도 경로 기준 1차 필터
    _MAX_AGE_DAYS = 30
    _cutoff = started - timedelta(days=_MAX_AGE_DAYS)
    _URL_YEAR_RE = re.compile(r"/(19\d{2}|20\d{2})/(?:0?[1-9]|1[0-2])/")

    def _article_age_ok(a) -> bool:
        link = getattr(a, "link", "") or ""
        title = getattr(a, "title", "") or ""
        dom = (getattr(a, "source_domain", "") or "").lower()
        # 가톨릭뉴스 지금여기가 2026-12-31 사이트 개편 시 2009~2012년 구기사를 최신 날짜로
        # 재색인해 구글 뉴스에 대량 유입되는 문제 차단 (직접 URL도 구번호 idxno<30000 제외)
        is_cnews = ("catholicnews.co.kr" in link.lower()
                    or "catholicnews.co.kr" in dom
                    or "가톨릭뉴스 지금여기" in title)
        if is_cnews:
            if "news.google.com" in link.lower():
                return False
            m_idx = re.search(r"idxno=(\d+)", link)
            if m_idx and int(m_idx.group(1)) < 30000:
                return False

        pub = getattr(a, "published", None)
        if pub is not None:
            try:
                p_dt = pub if pub.tzinfo else pub.replace(tzinfo=KST)
                if p_dt.astimezone(KST) < _cutoff:
                    return False
            except Exception:
                pass
        m_yr = _URL_YEAR_RE.search(link)
        if m_yr:
            yr = int(m_yr.group(1))
            if yr < started.year - 1:
                return False
        return True

    _stale = [a for a in raw if not _article_age_ok(a)]
    raw = [a for a in raw if _article_age_ok(a)]
    if _stale:
        _say(quiet, f"구기사 제외 ({_MAX_AGE_DAYS}일 초과)  {len(_stale)}건")

    kept, dropped = tone_mod.apply_tone_filter(raw)
    _say(quiet, f"톤필터  통과 {len(kept)} / 탈락 {len(dropped)}")
    if args.explain:
        print("\n--- 탈락 사유 ---")
        print(tone_mod.explain(dropped))
        print("--- 끝 ---\n")

    hist = history_mod.History(args.state_dir)
    unique, removed = history_mod.dedupe(kept, hist, check_history=not args.no_history)
    _say(quiet, f"중복제거  {len(kept)} → {len(unique)}")
    if not unique:
        _say(quiet, "새 기사가 없습니다 — 초안을 만들지 않고 종료합니다.")
        return 3

    # 2차 신선도 검증: RSS 날짜가 누락됐거나 사이트 개편으로 재색인된
    # 2009·2012년 같은 구기사를 막기 위해, 상위 후보의 실제 기사 페이지 작성일을 확인한다.
    def _probe_page_date(url: str) -> datetime | None:
        if not url or not url.startswith("http") or "news.google.com" in url:
            return None
        import urllib.request
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 (compatible; SoliDeoDigest/1.0)"},
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                chunk = resp.read(120000).decode("utf-8", errors="ignore")
        except Exception:
            return None
        found: list[datetime] = []
        for pat in (
            r'(?:입력|등록|작성|발행)\s*[:\s]*(20\d{2}|19\d{2})[-./](\d{1,2})[-./](\d{1,2})',
            r'(?:article:published_time|datePublished)["\']?\s*(?:content=|:\s*)"?(20\d{2}|19\d{2})[-./](\d{1,2})[-./](\d{1,2})',
        ):
            for m in re.finditer(pat, chunk, re.I):
                try:
                    dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=KST)
                    if 1995 <= dt.year <= started.year + 1:
                        found.append(dt)
                except ValueError:
                    continue
        # CMS 개편으로 meta 날짜가 최근으로 덮어쓰여도 실제 본문 '입력 YYYY.MM.DD'가
        # 가장 이른 날짜로 잡히도록 최솟값(가장 오래된 작성일)을 채택한다.
        return min(found) if found else None

    # 후보를 넉넉히(limit*3) 먼저 뽑아 실제 페이지 날짜를 검증한 뒤 최종 limit편 확정
    # 같은 사건·동일 보도자료(언론사만 다른 기사) 중복 차단
    def _event_tokens(title: str) -> set[str]:
        base = re.sub(r"\s*[-–—|]\s*[^-–—|]{1,25}$", "", title or "")
        return {t for t in re.findall(r"[가-힣A-Za-z0-9]{2,}", base) if len(t) >= 2}

    _LITURGICAL_STOP = {
        "천주의", "성모", "마리아", "대축일", "주님", "성탄", "부활",
        "사순", "대림", "미사", "봉헌", "교황", "가톨릭", "천주교",
        "한국", "서울", "성당", "교구", "2026", "2027", "2026년", "2027년",
    }

    def _same_event(t1: set[str], t2: set[str]) -> bool:
        if not t1 or not t2:
            return False
        common = t1 & t2
        specific = common - _LITURGICAL_STOP
        if len(specific) >= 3:
            return True
        if len(common) >= 5 and len(specific) >= 1:
            return True
        return len(specific) >= 2 and (len(common) / min(len(t1), len(t2))) >= 0.55

    _pre_pool = history_mod.pick_issue(unique, limit=max(args.limit * 3, 24))
    _fresh_pool = []
    _picked_tokens: list[set[str]] = []
    _page_stale = 0
    _same_evt_dropped = 0
    _page_cutoff = started - timedelta(days=45)
    for a in _pre_pool:
        toks = _event_tokens(getattr(a, "title", "") or "")
        if any(_same_event(toks, prev) for prev in _picked_tokens):
            _same_evt_dropped += 1
            continue
        real_dt = _probe_page_date(getattr(a, "link", "") or "")
        if real_dt is not None:
            if real_dt < _page_cutoff:
                _page_stale += 1
                continue
            a.published = real_dt
        _fresh_pool.append(a)
        _picked_tokens.append(toks)
        if len(_fresh_pool) >= args.limit:
            break
    if _page_stale:
        _say(quiet, f"본문 작성일 구기사 제외 (45일 초과)  {_page_stale}건")
    if _same_evt_dropped:
        _say(quiet, f"동일 사건 중복 제외  {_same_evt_dropped}건")
    picked = _fresh_pool if _fresh_pool else history_mod.pick_issue(unique, limit=args.limit)

    os.makedirs("draft", exist_ok=True)
    payload = []
    for a in picked:
        d = {k: getattr(a, k) for k in _ART_SIMPLE}
        d["published"] = a.published.isoformat() if a.published else ""
        d["title_variants"] = a.title_variants or {}
        payload.append(d)
    with open("draft/issue.json", "w", encoding="utf-8") as fh:
        json.dump(
            {"saved_at": started.isoformat(), "concept": cinfo["concept"], "articles": payload},
            fh, ensure_ascii=False, indent=1,
        )

    # 편집자가 고치는 파일 — `NN| 제목`
    with open("draft/titles.txt", "w", encoding="utf-8") as fh:
        fh.write("# 이번 호 초안 편집 가이드\n")
        fh.write("#   1. 제목 수정: `|` 뒤의 문구를 고치면 그대로 발행됩니다. 앞 번호(NN)는 바꾸지 마세요.\n")
        fh.write("#   2. 기사 제외: 싣지 않을 기사는 그 줄을 지우거나 맨 앞에 `#` 을 붙이세요.\n")
        fh.write("#      (실수로 모든 줄을 지우면 안전장치로 원래 초안 전체가 유지됩니다.)\n")
        fh.write("#   3. 커버스토리 지정: cover.txt 에 `lead: NN` (아래 원래 번호 기준)을 추가하세요.\n")
        fh.write("#   4. 전례 시기 색: cover.txt 에 `season: 대림/사순/연중/성탄/부활` 중 하나를 쓸 수 있습니다.\n")
        for i, a in enumerate(picked, 1):
            fh.write(f"{i:02d}| {a.title}\n")

    _say(quiet, f"\n초안  {len(picked)}편  → draft/issue.json · draft/titles.txt")
    for i, a in enumerate(picked, 1):
        _dt_s = a.published.strftime("%Y-%m-%d") if getattr(a, "published", None) else "날짜미상"
        _say(quiet, f"  {i:02d}  {a.title}   ({a.source_name} · {_dt_s})")
    return 0


# ─────────────────────────────────────────────────────────────
# 초안 읽기 + 제목 다듬기 + 줄 삭제 제외 + 커버스토리 승격
# ─────────────────────────────────────────────────────────────
def load_draft(path: str = "draft/issue.json"):
    from lifedigest.collect import Article
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    arts = []
    for d in data["articles"]:
        pub = d.get("published") or ""
        arts.append(Article(
            title=d["title"], link=d["link"], source_name=d["source_name"],
            source_key=d["source_key"], source_kind=d["source_kind"],
            base_score=d["base_score"],
            published=datetime.fromisoformat(pub) if pub else None,
            summary_raw=d.get("summary_raw", ""), body=d.get("body", ""),
            source_domain=d.get("source_domain", ""),
            topic=d.get("topic", ""), tone_score=d.get("tone_score", 0.0),
            tone_verdict=d.get("tone_verdict", "keep"),
            tone_reasons=d.get("tone_reasons", []),
            korean_title=d.get("korean_title", ""),
            title_variants=d.get("title_variants", {}) or {},
            digest_note=d.get("digest_note", ""),
        ))
    return arts, data.get("concept", "")


def apply_editorial_plan(
    articles: list,
    titles_path: str | None = "draft/titles.txt",
    lead_orig_idx: int | None = None,
) -> tuple[list, dict[int, str], list[int], bool, dict[int, int], str | None]:
    """Apply `draft/titles.txt` edits & deletions and `cover.txt` `lead: NN`.

    Returns:
        (final_articles, edited_by_new_pos, excluded_orig_indices,
         lead_locked, orig_to_new_pos, warning_msg)
    All indices in dicts/lists are 1-based.
    `lead_orig_idx` refers to the *original* draft number before deletions.
    """
    total = len(articles)
    indexed: list[tuple[int, object]] = [(i, a) for i, a in enumerate(articles, 1)]
    edited_orig: dict[int, str] = {}
    excluded_orig: list[int] = []
    warning: str | None = None

    if titles_path and os.path.exists(titles_path):
        pat = re.compile(r"^\s*(\d{1,2})\s*\|\s*(\S.*?)\s*$")
        seen_orig: list[int] = []
        seen_set: set[int] = set()
        new_titles: dict[int, str] = {}
        with open(titles_path, encoding="utf-8") as fh:
            for ln in fh:
                stripped = ln.strip()
                if not stripped or stripped.startswith("#") or "|" not in stripped:
                    continue
                m = pat.match(ln.rstrip("\r\n"))
                if not m:
                    continue
                idx, new_title = int(m.group(1)), m.group(2).strip()
                if 1 <= idx <= total and idx not in seen_set:
                    seen_set.add(idx)
                    seen_orig.append(idx)
                    new_titles[idx] = new_title

        if not seen_orig:
            warning = (
                f"{titles_path} 에 유효한 기사 줄이 없어 안전장치로 원래 초안 {total}편을 모두 유지합니다."
            )
        else:
            # Keep original draft order among retained lines; deletions or `#` exclude articles.
            excluded_orig = [i for i in range(1, total + 1) if i not in seen_set]
            kept: list[tuple[int, object]] = []
            for orig_idx, a in indexed:
                if orig_idx not in seen_set:
                    continue
                nt = new_titles.get(orig_idx, "")
                if nt and nt != a.title:
                    a.title = nt
                    a.korean_title = ""      # compose 가 새 제목으로 다시 짓게
                    a.title_variants = {}
                    a.digest_note = ""
                    edited_orig[orig_idx] = nt
                kept.append((orig_idx, a))
            indexed = kept

    lead_locked = False
    if lead_orig_idx is not None:
        match_pos = next((pos for pos, (oi, _) in enumerate(indexed) if oi == lead_orig_idx), None)
        if match_pos is not None:
            pair = indexed.pop(match_pos)
            indexed.insert(0, pair)
            lead_locked = True
        else:
            extra = (
                f"lead: {lead_orig_idx:02d} 기사가 제외되었거나 범위를 벗어나(1~{total}) 기본 순서로 발행합니다."
            )
            warning = f"{warning} / {extra}" if warning else extra

    final_articles = [a for _, a in indexed]
    orig_to_new = {orig_idx: new_pos for new_pos, (orig_idx, _) in enumerate(indexed, 1)}
    edited_new = {orig_to_new[oi]: t for oi, t in edited_orig.items() if oi in orig_to_new}
    return final_articles, edited_new, excluded_orig, lead_locked, orig_to_new, warning


def apply_title_overrides(articles: list, path: str = "draft/titles.txt") -> dict[int, str]:
    """Backwards-compatible wrapper that mutates `articles` in place."""
    final_arts, edited_new, _, _, _, _ = apply_editorial_plan(articles, titles_path=path)
    articles[:] = final_arts
    return edited_new


# ─────────────────────────────────────────────────────────────
# 2단계 — 발행 (초안 로드 → 편집 반영 → 이미지·카피·렌더 → 발송)
# ─────────────────────────────────────────────────────────────
def draft_publish(args) -> int:
    from lifedigest import compose as compose_mod
    from lifedigest import history as history_mod
    from lifedigest import images as images_mod
    from lifedigest import override as override_mod
    from lifedigest import render_email, render_text

    quiet = args.quiet
    started = datetime.now(KST)
    issue_date = started.date()

    raw_picked, concept_text = load_draft()
    orig_count = len(raw_picked)
    _say(quiet, f"초안 로드  {orig_count}편  (기준일: {issue_date})")

    ov = override_mod.load(args.cover)
    titles_path = None
    for candidate in (args.titles, "draft/titles.txt"):
        if candidate and os.path.exists(candidate):
            titles_path = candidate
            break

    picked, edited, excluded, lead_locked, orig_to_new, warn = apply_editorial_plan(
        raw_picked, titles_path=titles_path, lead_orig_idx=ov.lead,
    )
    if warn:
        _say(quiet, f"  [주의] {warn}")
    if excluded:
        _say(quiet, f"  기사 제외  {', '.join(f'{i:02d}' for i in excluded)} ({len(excluded)}편 제외 → {len(picked)}편 발행)")
    if lead_locked and ov.lead is not None:
        _say(quiet, f"  커버스토리 고정  원본 {ov.lead:02d}번 → 01번 ({picked[0].title})")
    if ov.season:
        _say(quiet, f"  전례 시기 색  {ov.season}")
    for new_pos in sorted(edited):
        _say(quiet, f"  제목 수정  {new_pos:02d} → {edited[new_pos]}")

    from life_digest import next_issue_no  # life_digest.py 에 정의된 호 번호 산출 함수
    issue_no = args.issue_no or next_issue_no(history_mod.History(args.state_dir))

    # ── images ──
    images = None
    if not args.no_images:
        _placeholder = compose_mod.ComposedIssue(theme="", cover_line="", standfirst="", engine="")
        _forced = ov.photo if ov.wants_photo else (args.photo or "")
        # `photo: NN` 도 삭제/승격 전 원래 초안 번호 기준으로 해석해 어긋남을 막는다.
        if _forced and _forced.isdigit():
            mapped = orig_to_new.get(int(_forced))
            if mapped:
                _forced = str(mapped)
        images = images_mod.collect_images(
            picked,
            _placeholder,
            f"{args.strip_prefix} {issue_no:02d} · {issue_date:%Y.%m.%d}",
            want_cover=False,
            want_thumbnails=not args.no_thumbs,
            forced_photo=_forced,
        )
        _say(quiet, f"[IMG] cover={images.get('cover_source') or 'none'} "
                    f"clean={'yes' if images.get('cover_clean') else 'no'} "
                    f"thumbs={len(images.get('thumbs') or {})}/{len(picked)}")
        if images.get("forced_photo_failed"):
            _say(quiet, f"[IMG] 지정 사진 사용 실패: {images['forced_photo_failed']} → 자동 선택")

    # ── compose ──
    _anchor = ""
    _pidx = (images or {}).get("photo_article")
    if lead_locked and picked:
        _art = picked[0]
        _anchor = (getattr(_art, "korean_title", "")
                   or getattr(_art, "title_key", "") or getattr(_art, "title", ""))
    elif _pidx and 1 <= _pidx <= len(picked):
        _art = picked[_pidx - 1]
        _anchor = (getattr(_art, "korean_title", "")
                   or getattr(_art, "title_key", "") or getattr(_art, "title", ""))

    issue = compose_mod.compose(
        picked,
        prefer=args.provider,
        allow_llm=not args.no_llm,
        voice=args.voice,
        anchor_title=_anchor,
    )
    # 직접 지정한 표지 문구가 최우선 (life_digest 와 동일 규칙)
    if ov.used and ov.cover_line:
        issue.cover_line, issue.cover_source = ov.cover_line, "manual"
    if ov.used and ov.standfirst:
        issue.standfirst = ov.standfirst

    # 에디터가 다듬은 제목은 모든 표면(이메일·웹·md)에서 그대로 나간다.
    for i, t in edited.items():
        if 1 <= i <= len(picked):
            if i - 1 < len(issue.titles_web):
                issue.titles_web[i - 1] = t
            if i - 1 < len(issue.titles_email):
                issue.titles_email[i - 1] = t
            if i - 1 < len(issue.titles_md):
                issue.titles_md[i - 1] = t

    # 제목 아래 작은 글씨(노트)가 원제나 원문 요약을 그대로 반복하면 지운다.
    def _norm(x: str) -> str:
        return re.sub(r"[^0-9A-Za-z가-힣]", "", x or "")

    for a in picked:
        nn = _norm(a.digest_note)
        if not nn:
            continue
        for other in (a.title, a.summary_raw):
            oo = _norm(other)
            if oo and (oo == nn or oo in nn or nn in oo):
                a.digest_note = ""
                break

    _say(quiet, f"카피  {issue.engine}  \"{_clean_line(issue.cover_line)}\"")

    if images is not None:
        images_mod.finish_cover(
            images,
            issue,
            f"{args.strip_prefix} {issue_no:02d} · {issue_date:%Y.%m.%d}",
        )

    # ── render ──
    stamp = started.strftime("%Y%m%d_%H%M%S")
    web_url = f"{SITE_BASE_URL}issues/{stamp}.html" if SITE_BASE_URL else ""
    next_week = _next_week_safe()

    stats = {
        "in issue": len(picked),
        "thumbs": f"{len(images.get('thumbs') or {})}/{len(picked)}" if images else "-",
        "cover": (images or {}).get("cover_source") or "none",
    }
    payload = render_text.build_payload(picked, issue, issue_no, issue_date, stats)

    img_dir = os.path.join(args.out, "img")
    disk_paths: dict[str, str] = {}
    if images:
        os.makedirs(img_dir, exist_ok=True)
        cov = images.get("cover")
        if cov:
            name = cov[0].split("@")[0] + ".jpg"
            with open(os.path.join(img_dir, name), "wb") as fh:
                fh.write(images.get("cover_preview") or cov[1])
            disk_paths[cov[0]] = "img/" + name
        cov_clean = images.get("cover_clean")
        if cov_clean:
            clean_name = cov_clean[0].split("@")[0] + ".jpg"
            with open(os.path.join(img_dir, clean_name), "wb") as fh:
                fh.write(cov_clean[1])
            disk_paths["__cover_clean__"] = "img/" + clean_name
            disk_paths[cov_clean[0]] = "img/" + clean_name

    render_kwargs = {
        "next_week": next_week,
        "web_url": web_url,
        "season": ov.season,
        "lead_locked": lead_locked,
    }
    email_disk = render_email.render_email(
        picked, issue, issue_no, issue_date,
        images=images, file_paths=disk_paths, **render_kwargs,
    )
    email_html = render_email.render_email(
        picked, issue, issue_no, issue_date,
        images=images, **render_kwargs,
    )
    reader_html = render_email.render_reader_web(
        picked, issue, issue_no, issue_date,
        images=images, file_paths=disk_paths, **render_kwargs,
    )

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, f"issue_{stamp}.json"), "w", encoding="utf-8") as fh:
        fh.write(render_text.render_json(payload))
    with open(os.path.join(args.out, f"issue_{stamp}_email.html"), "w", encoding="utf-8") as fh:
        fh.write(email_disk)
    with open(os.path.join(args.out, f"issue_{stamp}_reader.html"), "w", encoding="utf-8") as fh:
        fh.write(reader_html)
    _say(quiet, f"렌더 완료 → {args.out}/issue_{stamp}_reader.html (+ _email.html)")

    if args.dry_run:
        _say(quiet, "(dry-run: 발송하지 않았습니다)")
        return 0

    # ── send ──
    if args.email:
        from lifedigest import mailer
        clean_title = _clean_line(issue.cover_line)
        subject = f"{args.subject_prefix} {issue_no:02d} · {clean_title}"
        mail_issue = copy.copy(issue)
        mail_issue.cover_line = clean_title
        # 본문에서 기사 썸네일을 생략하므로 미참조 CID가 Gmail 첨부파일 칩으로
        # 붙지 않도록 cover만 메일러에 전달한다.
        mail_images = {"cover": images["cover"]} if (images and images.get("cover")) else None
        try:
            mailer.send(email_html, subject, picked, mail_issue, images=mail_images)
        except mailer.MailError as exc:
            print(f"  메일 실패: {exc}", file=sys.stderr)
            return 4
        _say(quiet, f"발송  {os.environ.get('MAIL_TO', '(미설정)')}")

    if args.commit_history:
        hist = history_mod.History(args.state_dir)
        hist.remember(picked, f"{issue_no:02d}")
        hist.save()
        _say(quiet, f"이력  {hist.path}")
    return 0


def _next_week_safe(concept_path: str = "concept.txt") -> str:
    try:
        from lifedigest.sources import load_concept
        nw = (load_concept().get("next_week", "") or "").strip()
        if nw:
            return nw
    except Exception:
        pass
    try:
        if os.path.exists(concept_path):
            with open(concept_path, encoding="utf-8") as fh:
                for raw in fh:
                    ln = raw.strip()
                    if not ln or ln.startswith("#"):
                        continue
                    m = re.match(r"^다음\s*주\s*[:：]\s*(.+)$", ln)
                    if m:
                        return m.group(1).strip()
    except Exception:
        pass
    return ""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="draft_flow", description="발행 전 편집 패스 — 초안 저장 / 초안 발행")
    p.add_argument("--save", action="store_true", help="1단계: 수집·선별 → draft/ 생성 (발송 없음)")
    p.add_argument("--publish", action="store_true", help="2단계: draft 로드 → 편집 반영 → 발송")
    p.add_argument("--titles", default="draft/titles.txt", help="제목 오버라이드 파일")
    p.add_argument("--limit", type=int, default=6)
    p.add_argument("--email", action="store_true")
    p.add_argument("--commit-history", action="store_true")
    p.add_argument("--state-dir", default=".state")
    p.add_argument("--out", default="news_output")
    p.add_argument("--sources")
    p.add_argument("--no-history", action="store_true")
    p.add_argument("--no-llm", action="store_true")
    p.add_argument("--provider", choices=["gemini", "openai"])
    p.add_argument("--voice", choices=["sensory", "quiet", "poetic"])
    p.add_argument("--no-images", action="store_true")
    p.add_argument("--no-thumbs", action="store_true")
    p.add_argument("--cover", metavar="FILE")
    p.add_argument("--photo", metavar="SPEC")
    p.add_argument("--issue-no", type=int)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--explain", action="store_true")
    p.add_argument("--subject-prefix", default="Soli Deo Vol.")
    p.add_argument("--strip-prefix", default="Vol.")
    p.add_argument("--quiet", action="store_true")
    return p


def main() -> int:
    args = build_parser().parse_args()
    if args.publish:
        return draft_publish(args)
    if args.save:
        return draft_save(args)
    print("--save 또는 --publish 를 지정하세요", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
