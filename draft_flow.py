#!/usr/bin/env python3
"""draft_flow — 발행 전 편집 패스 (2단계 발행).

자동 발행을 '뽑기'와 '내보내기'로 나눈다.

    python draft_flow.py --save        # 1단계: 수집·선별만 — draft/issue.json + draft/titles.txt
                                       #        (스케줄이 자동으로 돌린다. 발송 없음)
    python draft_flow.py --publish     # 2단계: 초안을 읽고 → titles.txt 로 제목을 다듬고 → 발송
                                       #        (Actions 에서 수동 실행)

편집 흐름:
    1. 목요일 밤(또는 금요일 밤) 스케줄이 초안을 만들어 저장소에 커밋한다.
    2. GitHub 에서 draft/titles.txt 를 연다 — `NN|제목` 줄의 제목을 자유롭게 고친다.
       (고치고 싶은 것만 고치면 된다. 지우면 원래 제목이 나간다.)
    3. Actions → Run workflow → stage: publish → 발송.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))

# Article → JSON → Article. dataclass 의 모든 문자열/숫자 필드를 오갈 수 있게.
_ART_SIMPLE = ("title", "link", "source_name", "source_key", "source_kind",
               "base_score", "summary_raw", "body", "source_domain",
               "topic", "tone_score", "tone_verdict", "digest_note")


def _say(quiet, *a):
    if not quiet:
        print(*a, flush=True)


# ─────────────────────────────────────────────────────────────
# 1단계 — 초안 저장
# ─────────────────────────────────────────────────────────────
def draft_save(args) -> int:
    from lifedigest import collect as collect_mod
    from lifedigest import tone as tone_mod
    from lifedigest import history as history_mod
    from lifedigest.sources import sources_for, load_concept

    quiet = getattr(args, "quiet", False)
    started = datetime.now(KST)
    cinfo = load_concept()
    if cinfo["concept"]:
        _say(quiet, f"컨셉  \"{cinfo['concept']}\"  (검색어 {len(cinfo['queries'])}개)")

    sources = sources_for(args.sources.split(",") if args.sources else None)
    raw = collect_mod.collect(sources)
    _say(quiet, f"수집  {len(raw)}건  [{datetime.now(KST):%H:%M:%S}]")

    # 커뮤니티·UGC 출처는 매거진 후보에서 제외한다 — 게시물이 사라지면
    # READ 링크가 차단 페이지로 이어지고 톤도 맞지 않는다.
    _UGC_HOSTS = ("pann.nate.com", "cafe.naver.com", "m.cafe.naver.com",
                  "kin.naver.com", "dcinside.com", "theqoo.net", "instiz.net",
                  "m.cafe.daum.net", "samjohn.com", "coolenjoy.com")
    def _is_ugc(a):
        hay = ((getattr(a, "source_domain", "") or "") + " " +
               (getattr(a, "link", "") or "")).lower()
        return any(h in hay for h in _UGC_HOSTS)
    _ugc = [a for a in raw if _is_ugc(a)]
    raw = [a for a in raw if not _is_ugc(a)]
    if _ugc:
        _say(quiet, f"커뮤니티 출처 제외  {len(_ugc)}건  "
                    f"({', '.join((getattr(a, 'source_domain', '') or '?') for a in _ugc[:3])})")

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

    picked = history_mod.pick_issue(unique, limit=args.limit)

    os.makedirs("draft", exist_ok=True)
    payload = []
    for a in picked:
        d = {k: getattr(a, k) for k in _ART_SIMPLE}
        d["published"] = a.published.isoformat() if a.published else ""
        d["title_variants"] = a.title_variants or {}
        payload.append(d)
    with open("draft/issue.json", "w", encoding="utf-8") as fh:
        json.dump({"saved_at": started.isoformat(),
                   "concept": cinfo["concept"], "articles": payload},
                  fh, ensure_ascii=False, indent=1)

    # 편집자가 고치는 파일 — `NN|제목`. 지금은 현재 제목으로 채워 나간다.
    with open("draft/titles.txt", "w", encoding="utf-8") as fh:
        fh.write("# 이번 호 초안 — `|` 뒤의 제목을 고치면 그대로 발행됩니다.\n")
        fh.write("# 고치고 싶은 것만 고치세요. 번호(NN)는 바꾸지 마세요.\n")
        fh.write("# 줄을 지우면 그 기사는 원래 제목으로 나갑니다.\n")
        for i, a in enumerate(picked, 1):
            fh.write(f"{i:02d}| {a.title}\n")

    _say(quiet, f"\n초안  {len(picked)}편  → draft/issue.json · draft/titles.txt")
    for i, a in enumerate(picked, 1):
        _say(quiet, f"  {i:02d}  {a.title}   ({a.source_name})")
    return 0


# ─────────────────────────────────────────────────────────────
# 초안 읽기 + 제목 다듬기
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


def apply_title_overrides(articles: list, path: str = "draft/titles.txt") -> dict[int, str]:
    """titles.txt 의 `NN|새 제목` 을 반영한다. {기사번호: 새 제목} 을 돌려준다."""
    if not os.path.exists(path):
        return {}
    applied = {}
    pat = re.compile(r"^\s*(\d{1,2})\s*\|\s*(\S.*?)\s*$")
    for ln in open(path, encoding="utf-8"):
        if ln.strip().startswith("#") or "|" not in ln:
            continue
        m = pat.match(ln.rstrip("\n"))
        if not m:
            continue
        idx, new_title = int(m.group(1)), m.group(2).strip()
        if 1 <= idx <= len(articles):
            a = articles[idx - 1]
            if new_title and new_title != a.title:
                a.title = new_title
                a.korean_title = ""      # compose 가 새 제목으로 다시 짓게
                a.title_variants = {}
                a.digest_note = ""
                applied[idx] = new_title
    return applied


# ─────────────────────────────────────────────────────────────
# 2단계 — 발행 (초안 로드 → 제목 반영 → 이미지·카피·렌더 → 발송)
# ─────────────────────────────────────────────────────────────
def draft_publish(args) -> int:
    from lifedigest import images as images_mod
    from lifedigest import override as override_mod
    from lifedigest import compose as compose_mod
    from lifedigest import render_email, render_text, render_web
    from lifedigest import tone as tone_mod
    from lifedigest import history as history_mod

    quiet = args.quiet
    started = datetime.now(KST)
    issue_date = started.date()

    picked, concept_text = load_draft()
    _say(quiet, f"초안 로드  {len(picked)}편  (저장: {issue_date})")
    edited: dict[int, str] = {}
    for path in (args.titles, "draft/titles.txt"):
        if os.path.exists(path):
            edited = apply_title_overrides(picked, path)
            for i in sorted(edited):
                _say(quiet, f"  제목 수정  {i:02d} → {edited[i]}")
            break

    from life_digest import next_issue_no  # life_digest.py 에 정의된 호 번호 산출 함수
    issue_no = args.issue_no or next_issue_no(history_mod.History(args.state_dir))

    # ── images ──
    images = None
    if not args.no_images:
        _placeholder = compose_mod.ComposedIssue(theme="", cover_line="", standfirst="", engine="")
        _early = override_mod.load(args.cover)
        _forced = _early.photo if _early.wants_photo else (args.photo or "")
        images = images_mod.collect_images(
            picked, _placeholder, f"{args.strip_prefix} {issue_no:02d} · {issue_date:%Y.%m.%d}",
            want_cover=False, want_thumbnails=not args.no_thumbs, forced_photo=_forced,
        )
        _say(quiet, f"[IMG] cover={images.get('cover_source') or 'none'} "
                    f"thumbs={len(images.get('thumbs') or {})}/{len(picked)}")
        if images.get("forced_photo_failed"):
            _say(quiet, f"[IMG] 지정 사진 사용 실패: {images['forced_photo_failed']} → 자동 선택")

    # ── compose ──
    _anchor = ""
    _pidx = (images or {}).get("photo_article")
    if _pidx and 1 <= _pidx <= len(picked):
        _art = picked[_pidx - 1]
        _anchor = (getattr(_art, "korean_title", "")
                   or getattr(_art, "title_key", "") or getattr(_art, "title", ""))
    issue = compose_mod.compose(picked, prefer=args.provider,
                                allow_llm=not args.no_llm, voice=args.voice,
                                anchor_title=_anchor)
    # 직접 지정한 표지 문구가 최우선 (life_digest 와 동일 규칙)
    ov = override_mod.load(args.cover)
    if ov.used and ov.cover_line:
        issue.cover_line, issue.cover_source = ov.cover_line, "manual"
        if ov.standfirst:
            issue.standfirst = ov.standfirst
    # 에디터가 다듬은 제목은 모든 표면(이메일·웹·md)에서 그대로 나간다 — 변형 재생성·예산 잘림 없음
    for i, t in edited.items():
        if 1 <= i <= len(picked):
            issue.titles_web[i - 1] = t
            issue.titles_email[i - 1] = t
            issue.titles_md[i - 1] = t

    # 제목 아래 작은 글씨(노트)가 원제나 원문 요약을 그대로 반복하면 지운다 —
    # 렌더러는 노트가 있을 때만 줄을 그리므로, 빈 노트는 아예 표시되지 않는다.
    # LLM이 실제로 쓴 미리보기 문장은 내용이 달라 남는다.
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
    _say(quiet, f"카피  {issue.engine}  \"{issue.cover_line}\"")

    if images is not None:
        images_mod.finish_cover(images, issue,
                                f"{args.strip_prefix} {issue_no:02d} · {issue_date:%Y.%m.%d}")

    # ── render ──
    stats = {"in issue": len(picked),
             "thumbs": f"{len(images.get('thumbs') or {})}/{len(picked)}" if images else "-",
             "cover": (images or {}).get("cover_source") or "none"}
    payload = render_text.build_payload(picked, issue, issue_no, issue_date, stats)
    img_dir = os.path.join(args.out, "img")
    disk_paths = {}
    if images:
        os.makedirs(img_dir, exist_ok=True)
        cov = images.get("cover")
        if cov:
            name = cov[0].split("@")[0] + ".jpg"
            with open(os.path.join(img_dir, name), "wb") as fh:
                fh.write(images.get("cover_preview") or cov[1])
            disk_paths[cov[0]] = "img/" + name
        for idx, (cid, data) in (images.get("thumbs") or {}).items():
            name = cid.split("@")[0] + ".jpg"
            with open(os.path.join(img_dir, name), "wb") as fh:
                fh.write(data)
            disk_paths[cid] = "img/" + name

    email_disk = render_email.render_email(picked, issue, issue_no, issue_date,
                                           images=images, file_paths=disk_paths)
    email_html = render_email.render_email(picked, issue, issue_no, issue_date, images=images)
    os.makedirs(args.out, exist_ok=True)
    stamp = started.strftime("%Y%m%d_%H%M%S")
    with open(os.path.join(args.out, f"issue_{stamp}.json"), "w", encoding="utf-8") as fh:
        fh.write(render_text.render_json(payload))
    with open(os.path.join(args.out, f"issue_{stamp}_email.html"), "w", encoding="utf-8") as fh:
        fh.write(email_disk)
    _say(quiet, f"렌더 완료 → {args.out}/issue_{stamp}_email.html")

    if args.dry_run:
        _say(quiet, "(dry-run: 발송하지 않았습니다)")
        return 0

    # ── send ──
    if args.email:
        from lifedigest import mailer
        subject = f"{args.subject_prefix} {issue_no:02d} · {issue.cover_line}"
        try:
            mailer.send(email_html, subject, picked, issue, images=images)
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


def _next_week_safe() -> str:
    try:
        from lifedigest.sources import load_concept
        return load_concept().get("next_week", "")
    except Exception:
        return ""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="draft_flow", description="발행 전 편집 패스 — 초안 저장 / 초안 발행")
    p.add_argument("--save", action="store_true", help="1단계: 수집·선별 → draft/ 생성 (발송 없음)")
    p.add_argument("--publish", action="store_true", help="2단계: draft 로드 → 제목 반영 → 발송")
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
