#!/usr/bin/env python3
"""Soli Deo — 가톨릭 주간 큐레이션. Weekly editorial digest for a Catholic magazine.

A weekly curator, not a news aggregator. It collects Catholic stories from the
week, throws most of them away on tone, removes anything the last issues
already covered, groups what survives into three sections (테마 픽 / 시선과
생각 / 영성과 삶), and drafts the editor's opening note and the cover line.

    python life_digest.py --dry-run            # collect + filter, print a report
    python life_digest.py --explain             # ...and show why things were dropped
    python life_digest.py --out news_output     # write issue.json / issue.md / preview.html
    python life_digest.py --email               # ...and send it

Environment
    GEMINI_API_KEY | OPENAI_API_KEY   optional — copy generation
    MAIL_ID / MAIL_PASS / MAIL_TO     required only for --email
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone, timedelta

# KST = UTC+9. A Saturday-morning send must be dated the week it belongs to,
# not the UTC date — this only matters around midnight, but getting it wrong
# shifts the issue number.
KST = timezone(timedelta(hours=9))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="life_digest",
        description="Soli Deo — 가톨릭 주간 큐레이션 다이제스트",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--limit", type=int, default=6, help="이번 호에 실을 기사 수 (기본 6 — 3개 섹션 × 2건)")
    p.add_argument("--explain", action="store_true", help="탈락 사유를 출력")
    p.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 리포트만")
    p.add_argument("--out", default="news_output", help="출력 디렉터리")
    p.add_argument("--email", action="store_true", help="Gmail로 발송")
    p.add_argument("--no-llm", action="store_true", help="LLM 없이 추출 요약만")
    p.add_argument("--provider", choices=["gemini", "openai"], help="LLM 강제 선택")
    p.add_argument("--sources", help="쉼표로 구분한 소스 key (sources.py 참고)")
    p.add_argument("--no-history", action="store_true",
                   help="발송 이력을 무시 (테스트용 — 실제 발송에는 쓰지 마세요)")
    p.add_argument("--commit-history", action="store_true",
                   help="이번 호를 발송 이력에 기록")
    p.add_argument("--state-dir", default=".state", help="이력 저장 위치")
    p.add_argument("--issue-no", type=int, help="호수 강제 지정 (기본: 주번호)")
    p.add_argument("--bodies", action="store_true",
                   help="본문까지 수집 (느림, 요약 품질 향상)")
    p.add_argument("--voice", choices=["sensory", "quiet", "poetic"],
                   help="제목 음성 (기본 sensory). titles.REGISTERS 참고")
    p.add_argument("--explain-titles", action="store_true",
                   help="제목이 각 자리에 맞는지 폭(columns)까지 출력")
    p.add_argument("--no-images", action="store_true",
                   help="이미지 없이 텍스트만 (기본: 커버 + 기사 썸네일)")
    p.add_argument("--no-thumbs", action="store_true",
                   help="기사 썸네일 생략, 커버만")
    p.add_argument("--cover", metavar="FILE",
                   help="커버라인·스탠드퍼스트를 직접 지정하는 파일 (기본 cover.txt)")
    p.add_argument("--show-cover", action="store_true",
                   help="cover.txt 가 실제로 어떻게 읽히는지 진단")
    p.add_argument("--photo", metavar="SPEC",
                   help="표지 사진 지정: 기사 번호(3) · 파일 경로 · URL")
    p.add_argument("--write-cover", action="store_true",
                   help="이번 호 문구로 cover.txt 초안을 만들고 종료")
    p.add_argument("--check-key", action="store_true",
                   help="LLM 키가 실제로 동작하는지 1회 호출로 확인하고 종료")
    p.add_argument("--quiet", action="store_true")
    return p


CODE_VERSION = "2026.10.30-sd"

def _show_cover(args) -> None:
    """Print exactly what the cover override resolves to, and why.

    "I set cover.png and got a different photo" can fail at three places: the
    line is commented out, the path is wrong, or the file never got committed.
    This answers all three without running a collection cycle.
    """
    from lifedigest import override as ov_mod
    from lifedigest import images as img_mod

    ov = ov_mod.load(getattr(args, "cover", None))
    path = getattr(ov, "source_path", None) or "(cover.txt 없음)"

    print("\n--- cover.txt 진단 ---")
    print(f"  파일      : {path}")

    if not ov.used:
        print("  상태      : 파일이 없거나 비어 있음 -> 자동 생성")
        print("  해결      : cover.txt 에 문구 두 줄 또는 photo: 줄을 넣으세요")
        print("--- 끝 ---\n")
        return

    print(f"  커버라인  : {ov.cover_line!r}")
    print(f"  스탠드    : {ov.standfirst!r}")

    if not ov.photo:
        print("  사진      : (지정 없음) -> 자동 선택")
        print("--- 끝 ---\n")
        return

    print(f"  사진 지정 : {ov.photo!r}")
    if ov.photo.isdigit():
        print("  해석      : 이번 호 기사 번호 -> 수집 후에야 확인 가능")
        print("--- 끝 ---\n")
        return

    data = img_mod._load_forced_photo(ov.photo, [], {})
    if data:
        found = img_mod._NOTE.get("forced_photo_found_at")
        print(f"  결과      : OK ({len(data):,} bytes)")
        if found:
            print(f"  실제 위치 : {found}")
            print("              (지정한 경로와 다름 - 파일명으로 찾았습니다)")
    else:
        print("  결과      : 실패")
        print(f"  이유      : {img_mod._NOTE.get('forced_photo_error')}")
        for p in (img_mod._NOTE.get("forced_photo_tried") or []):
            print(f"  찾아본 곳 : {p}")
    print("--- 끝 ---\n")

def next_issue_no(history, today=None) -> int:
    """ISO week number for the issue.

    The earlier version of the LIFE & engine counted SEND HISTORY ENTRIES + 1,
    so every manual re-run during testing bumped the number. That is wrong on
    two counts — re-running the same week should not mint a new issue, and a
    skipped week should not skip a number either.

    An issue is identified by the week it covers, so the number is the ISO
    week. Deterministic: same week, same number, however many times you run
    it. Soli Deo 의 Vol. 번호도 이 규칙을 따른다 — 창간 주가 몇 번째 주냐에
    따라 Vol. 44 가 될 수 있고, 다음 주는 Vol. 45 다.
    """
    import datetime as _dt

    d = today or _dt.date.today()
    week = d.isocalendar()[1]

    # A magazine does not run issue 1-52 and then start over; it keeps counting.
    return week

def check_key(provider: str | None) -> int:
    """Exercise the configured LLM once and report exactly what happened.

    Kept separate from a full run because the two things a user needs to know
    when titles are not being polished are (a) is a key visible to Python, and
    (b) does the API accept it. Making them wait for a full collect to
    discover a typo'd key is needless.
    """
    import os
    from lifedigest import compose as compose_mod

    g = os.environ.get("GEMINI_API_KEY", "")
    o = os.environ.get("OPENAI_API_KEY", "")
    model = os.environ.get("GEMINI_MODEL", compose_mod.DEFAULT_GEMINI_MODEL)

    def mask(v: str) -> str:
        v = (v or "").strip()
        if not v:
            return "(없음)"
        return v[:6] + "…" + v[-4:] if len(v) > 12 else "(짧음: " + str(len(v)) + "자)"

    print("── LLM 키 점검 ──────────────────────────────")
    print(f"  GEMINI_API_KEY   {mask(g)}")
    print(f"  GEMINI_MODEL     {model}")
    print(f"  OPENAI_API_KEY   {mask(o)}")
    print()

    order = []
    if provider in (None, "gemini") and g.strip():
        order.append(("gemini", g.strip(), compose_mod._call_gemini))
    if provider in (None, "openai") and o.strip():
        order.append(("openai", o.strip(), compose_mod._call_openai))

    if not order:
        print("  결과: 사용할 키가 없습니다.")
        print()
        print("  해결:")
        import sys as _sys
        if _sys.platform.startswith("win"):
            print('    set GEMINI_API_KEY=AIza...            (cmd)')
            print('    $env:GEMINI_API_KEY="AIza..."         (PowerShell)')
        else:
            print('    export GEMINI_API_KEY="AIza..."       (새 터미널에서)')
        print("    또는 GitHub Actions Secrets에 등록")
        return 1

    prompt = (
        '다음 JSON만 출력하세요: {"ok": true, "note": "연결 확인"}'
    )

    for name, key, fn in order:
        print(f"  {name} 호출 중 …")
        raw, err = fn(prompt, key, timeout=40)
        if err:
            print(f"  ✗ 실패: {err}")
            continue
        if not raw:
            print("  ✗ 응답이 비어 있습니다")
            continue
        parsed = compose_mod._extract_json(raw)
        if parsed is None:
            print(f"  ! 응답은 왔지만 JSON이 아닙니다 ({len(raw)}자)")
            print(f"    앞부분: {raw[:120]}")
            continue
        print("  ✓ 정상 동작합니다")
        print(f"    응답: {raw[:110]}")
        print()
        print("  이제 서두와 제목이 생성됩니다:")
        print("    python life_digest.py --dry-run")
        return 0

    print()
    print("  결과: 키는 있으나 호출이 실패했습니다. 위 메시지를 확인하세요.")
    return 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if getattr(args, "show_cover", False):
        _show_cover(args)
        return 0

    # Stamp the code version into every run. Reading a stale GitHub Actions log
    # and guessing whether it reflects the current code is a real cost; one line
    # settles it.
    if not getattr(args, "quiet", False):
        print(f"  코드 버전 {CODE_VERSION}", flush=True)

    from lifedigest import collect as collect_mod
    from lifedigest import compose as compose_mod
    from lifedigest import history as history_mod
    from lifedigest import render_email, render_text, render_web
    from lifedigest import sources as sources_mod
    from lifedigest import tone as tone_mod

    say = (lambda *a: None) if args.quiet else print

    if getattr(args, "check_key", False):
        return check_key(args.provider)

    started = datetime.now(KST)
    issue_date = started

    # 주간 컨셉 — 수집(queries)과 문구 생성(concept)의 공통 입력.
    cinfo = sources_mod.load_concept()
    next_week = cinfo.get("next_week", "")

    say(f"Soli Deo  Vol. —  {issue_date:%Y. %m. %d}  ({issue_date:%a})")
    # A one-line banner at the top. The Actions log view shows the beginning of
    # a step, and --explain can emit hundreds of lines; anything printed after
    # that is effectively invisible to the person reading the run.
    say("")
    if cinfo["concept"]:
        say(f"  테마  \"{cinfo['concept']}\"  ({cinfo['file'] or 'concept.txt'})")

    # ── 1. collect ────────────────────────────────────────────────────────
    keys = args.sources.split(",") if args.sources else None
    srcs = sources_mod.sources_for(keys)
    say(f"  수집  {len(srcs)}개 소스 …")
    raw = collect_mod.collect(srcs)
    say(f"        원본 {len(raw)}건")

    if not raw:
        say("  수집된 기사가 없습니다. 네트워크 또는 피드 상태를 확인하세요.")
        return 2

    # ── 2. optional bodies ────────────────────────────────────────────────
    if args.bodies:
        say(f"  본문  {min(len(raw), 40)}건 추출 …")
        import concurrent.futures as cf
        top = raw[:40]
        with cf.ThreadPoolExecutor(max_workers=8) as pool:
            for art, body in zip(top, pool.map(lambda a: collect_mod.fetch_body(a.link), top)):
                art.body = body

    # ── 3. tone filter ────────────────────────────────────────────────────
    kept, dropped = tone_mod.apply_tone_filter(raw)
    say(f"  톤필터  통과 {len(kept)} / 탈락 {len(dropped)}")
    if args.explain:
        print("\n--- 탈락 사유 ---")
        print(tone_mod.explain(dropped))
        print("--- 끝 ---\n")

    # ── 4. dedupe + history ───────────────────────────────────────────────
    hist = history_mod.History(args.state_dir)
    unique, removed = history_mod.dedupe(kept, hist, check_history=not args.no_history)
    say(f"  중복제거  {len(kept)} → {len(unique)}  "
        f"(url/유사 {sum(1 for _, r in removed if r != 'already_sent')}, "
        f"지난 호 {sum(1 for _, r in removed if r == 'already_sent')})")

    if not unique:
        say("  새 기사가 없습니다. 이번 주는 발송하지 않는 편이 낫습니다.")
        return 3

    # ── 5. pick the issue ─────────────────────────────────────────────────
    picked = history_mod.pick_issue(unique, limit=args.limit)
    secs = render_email.split_sections(picked)
    say(f"  편성  {len(picked)}편 "
        f"(테마 {len(secs['theme'])} / 시선 {len(secs['society'])} / 영성 {len(secs['spirit'])})"
        f"  [{datetime.now(KST):%H:%M:%S}]")

    issue_no = args.issue_no or next_issue_no(hist)

    # ── 6. images first ───────────────────────────────────────────────────
    images = None
    if not args.no_images:
        from lifedigest import images as images_mod
        say("  이미지  기사 사진 수집 중 (가장 오래 걸리는 단계, 1~2분) …")
        # Only the thumbnails and the bare photograph are needed here; the
        # type is drawn later, once the copy exists and the cover line can be
        # written around the picture.
        _placeholder = compose_mod.ComposedIssue(
            theme="", cover_line="", standfirst="", engine="",
        )
        # The override is read before images now: it can also choose the cover
        # photograph, which has to be known before the picture is picked.
        from lifedigest import override as _override_mod
        _early = _override_mod.load(args.cover)
        _forced = ""
        if _early.wants_photo:
            _forced = _early.photo
        elif args.photo:
            _forced = args.photo

        images = images_mod.collect_images(
            picked, _placeholder, f"Vol. {issue_no:02d} · {issue_date:%Y.%m.%d}",
            want_cover=False, want_thumbnails=not args.no_thumbs,
            forced_photo=_forced,
        )
        got = len(images.get("thumbs") or {})
        src = images.get("cover_source")
        # Compact, greppable tags. `--explain` emits hundreds of lines and the
        # Actions log view shows the top of a step, so anything verbose printed
        # here is effectively invisible. These four lines are all that matter.
        say(f"[IMG] cover={src or 'none'} thumbs={got}/{len(picked)}")

        # A specified photo that could not be used must never be silent: the
        # symptom is a random article photo on the cover and no explanation.
        if images.get("forced_photo_failed"):
            say(f"[IMG] 지정 사진 사용 실패: {images['forced_photo_failed']}")
            say(f"[IMG]   이유: {images.get('forced_photo_error')}")
            for p in (images.get("forced_photo_tried") or []):
                say(f"[IMG]   찾아본 경로: {p}")
            say("[IMG]   → 자동 선택으로 대체했습니다")

        if images.get("cover_error"):
            say(f"[IMG] cover_error={images['cover_error']}")
        if images.get("ai_error"):
            say(f"[IMG] ai_error={images['ai_error']}")
        if src == "typographic" and images.get("cover_refused"):
            say(f"[IMG] photo_refused={images['cover_refused']}")

    # ── 7. compose copy (after images, so the line can match the photo) ──
    _anchor = ""
    _pidx = (images or {}).get("photo_article")
    if _pidx and 1 <= _pidx <= len(picked):
        _art = picked[_pidx - 1]
        # korean_title is set BY compose(); at this point only the raw
        # headline exists. Reading korean_title here returned "" every time.
        _anchor = (getattr(_art, "korean_title", "")
                   or getattr(_art, "title_key", "")
                   or getattr(_art, "title", ""))
    issue = compose_mod.compose(picked, prefer=args.provider,
                               allow_llm=not args.no_llm, voice=args.voice,
                               anchor_title=_anchor, concept_text=cinfo["concept"])

    # A hand-written cover line outranks everything the program produced.
    # "What is this issue about" is an editorial judgement, not an inference.
    from lifedigest import override as override_mod
    ov = override_mod.load(args.cover)
    if ov.used:
        if ov.cover_line:
            say(f"  표지  문구 지정  \"{ov.cover_line}\"")
            issue.cover_line = ov.cover_line
            if ov.standfirst:
                issue.standfirst = ov.standfirst
            issue.cover_source = "manual"
        else:
            say(f"  표지  문구 자동  \"{issue.cover_line}\"  (사진만 지정됨)")
    else:
        say(f"  표지  자동 생성  \"{issue.cover_line}\"  (cover.txt 로 직접 지정 가능)")

    # --write-cover stops here with a ready-to-edit file.
    if args.write_cover:
        from lifedigest import override as _ov
        target = args.cover or "cover.txt"
        okw = _ov.write_template(target, issue.cover_line, issue.standfirst)
        if okw:
            say(f"  cover  {target} 작성 완료")
            say(f"         {issue.cover_line}")
            say(f"         {issue.standfirst}")
            say("")
            say("  이 파일의 두 줄을 고치고 커밋하면 다음 실행부터 적용됩니다.")
            return 0
        say(f"  cover  {target} 를 쓸 수 없습니다")
        return 1

    # If the cover photograph came from a particular story, the cover line must
    # describe that story — otherwise the magazine promises one thing and shows
    # another, which is exactly what a reader notices first.
    photo_idx = (images or {}).get("photo_article")
    if photo_idx and 1 <= photo_idx <= len(picked):
        anchor_art = picked[photo_idx - 1]
        issue.cover_anchor = getattr(anchor_art, "korean_title", "")
        say(f"        표지 사진 출처: {photo_idx:02d}. {issue.cover_anchor[:40]}")
    say(f"  카피  {issue.engine} · 음성 {issue.voice}  \"{issue.cover_line}\"")
    for w in issue.warnings:
        say(f"        ! {w}")

    # Now that the cover line exists, draw the cover with it. The photograph
    # (if any) was already fetched; only the type changes.
    if images is not None:
        images_mod.finish_cover(
            images, issue, f"Vol. {issue_no:02d} · {issue_date:%Y.%m.%d}",
        )
        src = images.get("cover_source")
        got = len(images.get("thumbs") or {})
        say(f"[IMG] cover={src or 'none'} thumbs={got}/{len(picked)}")
        if images.get("photo_article"):
            say(f"[IMG] photo_from=art{images['photo_article']}")
        if images.get("cover_refused"):
            say(f"[IMG] photo_refused={images['cover_refused']}")

    # ── 8. stats + render ─────────────────────────────────────────────────
    stats = {
        "collected": len(raw),
        "after tone": len(kept),
        "after dedupe": len(unique),
        "in issue": len(picked),
        "dropped": len(dropped),
        "already sent": sum(1 for _, r in removed if r == "already_sent"),
    }

    # Diagnostics go into the payload, not just stdout. GitHub Actions shows
    # the Summary tab by default and hides the raw log behind a click; a reason
    # that only reaches stdout is a reason nobody reads.
    if images:
        if images.get("ai_error"):
            stats["ai cover"] = images["ai_error"]
        if images.get("cover_error"):
            stats["cover error"] = images["cover_error"]
        if images.get("cover_refused"):
            stats["photo cover"] = images["cover_refused"]
        stats["thumbs"] = f"{len(images.get('thumbs') or {})}/{len(picked)}"
        stats["cover"] = images.get("cover_source") or "none"
    payload = render_text.build_payload(picked, issue, issue_no, issue_date, stats)
    # Two renderings of the same email:
    #   email_disk  -> img/... paths, so the saved HTML opens correctly in a
    #                  browser (cid: is meaningless outside a MIME message)
    #   email_html  -> cid:... references, for the actual send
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

    email_disk = render_email.render_email(
        picked, issue, issue_no, issue_date,
        images=images, file_paths=disk_paths,
        next_week=next_week,
    )
    email_html = render_email.render_email(
        picked, issue, issue_no, issue_date, images=images,
        next_week=next_week,
    )
    md = render_text.render_markdown(payload)
    js = render_text.render_json(payload)

    if args.dry_run:
        say("\n--- 이번 호 미리보기 ---")
        print(f"\n  {issue.cover_line}")
        print(f"  {issue.standfirst}\n")
        if issue.opening:
            print(f"  [서두] {issue.opening}\n")
        for i, a in enumerate(picked, 1):
            print(f"  {i:02d}  [{a.tone_score:+.2f}] {a.korean_title or a.title}")
            print(f"      {a.source_name} · {tone_mod.topic_label(a.topic)}")
            print(f"      {a.digest_note[:110]}")
            print()
        say("(dry-run: 파일을 쓰지 않았습니다)")
        return 0

    stamp = started.strftime("%Y%m%d_%H%M%S")
    outdir = args.out
    os.makedirs(outdir, exist_ok=True)

    paths = {
        "json": os.path.join(outdir, f"issue_{stamp}.json"),
        "md": os.path.join(outdir, f"issue_{stamp}.md"),
        "preview": os.path.join(outdir, f"preview_{stamp}.html"),
        "email": os.path.join(outdir, f"issue_{stamp}_email.html"),
    }
    with open(paths["json"], "w", encoding="utf-8") as fh:
        fh.write(js)
    with open(paths["md"], "w", encoding="utf-8") as fh:
        fh.write(md)
    # the saved file uses img/ paths; the mail uses the cid: version
    with open(paths["email"], "w", encoding="utf-8") as fh:
        fh.write(email_disk)

    preview = render_web.render_web(
        picked, issue, issue_no, issue_date,
        email_relpath=os.path.basename(paths["email"]), stats=stats,
        images=images, outdir=outdir,
    )
    with open(paths["preview"], "w", encoding="utf-8") as fh:
        fh.write(preview)

    say(f"  저장  {outdir}/issue_{stamp}.{{json,md}}")
    say(f"        {outdir}/preview_{stamp}.html")

    # ── 9. send ───────────────────────────────────────────────────────────
    if args.email:
        from lifedigest import mailer
        subject = f"Soli Deo Vol. {issue_no:02d} · {issue.cover_line}"
        try:
            mailer.send(email_html, subject, picked, issue, images=images)
        except mailer.MailError as exc:
            print(f"  메일 실패: {exc}", file=sys.stderr)
            return 4
        say(f"  발송  {os.environ.get('MAIL_TO', '(미설정)')}")

    # ── 10. history ───────────────────────────────────────────────────────
    if args.commit_history:
        hist.remember(picked, f"{issue_no:02d}")
        hist.save()
        say(f"  이력  {hist.path} ({len(hist.entries)}건)")

    if images:
        print()
        print("=" * 62)
        print(" IMAGE SUMMARY  (this is the line to report if a cover is missing)")
        print("=" * 62)
        print(f"  cover source : {images.get('cover_source') or 'none'}")
        print(f"  thumbnails   : {len(images.get('thumbs') or {})}/{len(picked)}")
        for k in ("cover_refused", "ai_error", "cover_error"):
            if images.get(k):
                print(f"  {k:<13}: {images[k]}")
        print("=" * 62)

    return 0


if __name__ == "__main__":
    sys.exit(main())
