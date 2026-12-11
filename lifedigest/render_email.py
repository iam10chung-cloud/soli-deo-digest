"""HTML email rendering — table-based, inline styles, no JS.

Why this is boring on purpose
-----------------------------
Email clients are not browsers. Gmail strips <style> blocks in some contexts,
Outlook uses Word's rendering engine, and Apple Mail is the only one that will
reliably honour anything modern. So:

- Every style is **inline**. No classes, no external CSS. That is why the markup
  looks repetitive — it is the only thing that survives.
- Layout is **tables** with `role="presentation"`. Flexbox and grid are unreliable
  or actively broken in Outlook.
- **No `mix-blend-mode`.** The poster's most distinctive move (type multiply-
  blended through the photograph) is impossible in email. Instead the masthead
  sits on a soft band that fakes the depth. This is an honest compromise.
- **No web fonts.** Ultra and Space Mono will not load in Gmail or Outlook. The
  masthead falls back to Georgia/serif, which is a different design but a
  readable one. If you need the exact typeface, the answer is an image header,
  not a font-face.
- Width is **600px** fixed. That is still the only width that renders the same
  everywhere.
- Dark mode: every colour is set explicitly on every element. Clients that
  auto-invert will still invert, but at least we don't rely on inherited colour.

Soli Deo differences (2026-10-30)
---------------------------------
- 마스트헤드와 모든 고정 문구가 Soli Deo 로 바뀌었다. 독자에게 보이는 자리에
  내부 값(생성 엔진 이름 등)이 새겨지지 않도록 하단 표시는 DESK_LABEL 고정
  문자열이다 — LIFE & No. 44에서 'extractive'가 그대로 찍혀 나온 교훈.
- 배너('이번 호 · …')는 자동 생성 테마가 아니라 스탠드퍼스트를 따른다.
  스탠드퍼스트는 cover.txt 2번째 줄로 고정할 수 있다.
- 기사 배치가 2섹션 자동 그룹이 아니라 3섹션 — 테마 픽 / 시선과 생각 /
  영성과 삶 — 이다. 분배 규칙은 split_sections().
- 에디터의 서두(issue.opening)가 배너 아래에 온다. 비어 있으면 블록 자체가
  사라진다.
- 푸터: 피드백 링크(선택), 다음 주 예고(선택), 발송 고지, 고정 약속 문구.

The palette matches the Soli Deo paper: paper #EFE8DC, ink #241C14, accent #A87F52.
"""

from __future__ import annotations

import html
from datetime import datetime

from .compose import ComposedIssue
from .collect import Article
from .tone import topic_label

PAPER = "#EFE8DC"
INK = "#241C14"
ACCENT = "#A87F52"
MUTED = "#8C8578"
RULE = "#D8CEBC"

SERIF = "Georgia, 'Times New Roman', serif"
MONO = "'Courier New', Courier, monospace"
# 섹션 제목용 고딕(산세리프). 기사 제목·본문은 세리프를 유지해 계층을 만든다.
# 맑은 고딕/Apple SD Gothic Neo까지 명시해 한글이 시스템 고딕으로 나오게 한다.
SANS = "Arial, '맑은 고딕', 'Apple SD Gothic Neo', sans-serif"

# ── Soli Deo 고정 문구 ──────────────────────────────────────────────
# 독자에게 보이는 자리에 내부 값이 새겨지지 않도록 모두 고정 문자열로 둔다.
MASTHEAD = "Soli Deo"
DESK_LABEL = "SOLI DEO DESK"
ARRIVAL_LINE = "매주 토요일에 만나 볼 수 있습니다"
# 창간 전 준비: 구글폼 등의 주소를 넣으면 피드백 블록이 켜진다. 빈 값이면 숨김.
FEEDBACK_URL = ""

# (key, 한글 제목, 영문 킥커) — 순서가 곧 메일 위에서의 순서다.
SECTIONS = (
    ("theme",   "이주의 메인 테마", "THEMA PICK"),
    ("society", "시선과 생각",     "SOCIETY &amp; CHURCH"),
    ("spirit",  "영성과 삶",       "SPIRITUALITY &amp; LIFE"),
)


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def _is_concept(a: Article) -> bool:
    """컨셉 검색(concept.txt)으로 들어온 기사인지 — 소스명 접두어로 판별한다."""
    return (a.source_name or "").startswith("컨셉")


def split_sections(articles: list[Article]) -> dict[str, list[Article]]:
    """기사를 3개 섹션에 나눠 담는다 (기본 각 2건 상한).

    - 테마 픽: 톤 점수 상위 2건. 컨셉 검색(concept.txt)으로 들어온 기사는
      base 1.2에 신앙 가점이 더해지므로 자연스럽게 상위에 온다 — '컨셉이
      먼저' 구조가 표면으로 나오는 지점이다.
    - 시선과 생각: 사회·교회·바티칸 계열 토픽.
    - 영성과 삶: 영성·묵상·전례 계열 토픽. '그 밖에'는 시선과 생각로 보낸다.

    2026-11-14 개정 (Vol. 46 실측): 컨셉 기사는 대부분 '영성과 삶'으로 분류되는데
    섹션 상한 2 때문에 아무리 많이 모여도 2개 슬롯만 받았다(컨셉 2/6). 컨셉 기사에
    한해 영성과 삶 상한을 4로 완화한다 — 컨셉 주간에는 컨셉 기사가 섹션을 주도하고,
    일반 소스 기사는 종전대로 2까지만 들어온다. 빈 섹션은 렌더러에서 건너뛴다.

    index 기반 배정: dataclass의 기본 eq는 필드가 같은 두 기사를 구분하지
    못하므로 멤버십 비교(a in bucket)를 쓰지 않는다. 편차 주(한 토픽 쏠림)에는
    배치가 유동적이고 남는 기사는 잘린다.
    """
    order = sorted(range(len(articles)), key=lambda i: -articles[i].tone_score)
    theme_ids = set(order[:2])
    out: dict[str, list[Article]] = {key: [] for key, _, _ in SECTIONS}
    for i in order:
        a = articles[i]
        spirit_cap = 4 if _is_concept(a) else 2
        if i in theme_ids and len(out["theme"]) < 2:
            out["theme"].append(a)
        elif a.topic == "spirit" and len(out["spirit"]) < spirit_cap:
            out["spirit"].append(a)
        elif len(out["society"]) < 2:
            out["society"].append(a)
        elif len(out["spirit"]) < spirit_cap:
            out["spirit"].append(a)
    return out


def _article_row(a: Article, index: int, last: bool, title: str | None = None,
                 thumb_cid: str | None = None,
                 file_paths: dict | None = None) -> str:
    border = "" if last else f"border-bottom:1px solid {RULE};"

    # No note -> no paragraph. Rendering an empty div leaves a mystery gap the
    # reader cannot interpret; omitting it reads as a deliberate short entry.
    note_html = ""
    if (a.digest_note or "").strip():
        note_html = (
            '<div style="font-family:' + SERIF + ';font-size:15px;line-height:1.62;'
            'color:#4A4038;padding-bottom:9px;">'
            + esc(a.digest_note) +
            '</div>'
        )

    # Thumbnail sits above the kicker and runs the full text column width.
    # cid: references only work in a multipart/related message — see mailer.py.
    thumb_html = ""
    if thumb_cid:
        thumb_html = (
            '<div style="padding-bottom:13px;">'
            '<a href="' + esc(a.link) + '" target="_blank" rel="noopener noreferrer" '
            'style="text-decoration:none;">'
            '<img src="' + esc(_src(thumb_cid, file_paths)) + '" width="530" alt="" '
            'style="display:block;width:100%;max-width:530px;height:auto;border:0;'
            'outline:none;text-decoration:none;">'
            '</a>'
            '</div>'
        )

    return f"""
      <tr>
        <td style="padding:0 0 30px 0;{border}">
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td width="34" valign="top" style="padding:2px 0 0 0;
                  font-family:{MONO};font-size:11px;line-height:18px;
                  letter-spacing:0.14em;color:{ACCENT};">
                {index:02d}
              </td>
              <td valign="top">
                {thumb_html}
                <div style="font-family:{MONO};font-size:10px;line-height:16px;
                     letter-spacing:0.18em;text-transform:uppercase;color:{MUTED};
                     padding-bottom:7px;">
                  {esc(topic_label(a.topic))}
                </div>
                <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;color:{INK};">
                  <div style="font-family:{SERIF};font-size:24px;line-height:1.22;
                       font-weight:700;letter-spacing:-0.01em;color:{INK};
                       padding-bottom:8px;">
                    {esc(title or a.korean_title or a.title)}
                  </div>
                </a>
                {note_html}
                <div style="font-family:{MONO};font-size:10px;line-height:16px;
                     letter-spacing:0.16em;text-transform:uppercase;color:{MUTED};">
                  {esc(a.source_domain or a.source_name)} &nbsp;·&nbsp;
                  <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer" style="color:{ACCENT};
                     text-decoration:none;border-bottom:1px solid {ACCENT};">READ</a>
                </div>
              </td>
            </tr>
          </table>
        </td>
      </tr>"""


def _src(cid: str, file_paths: dict | None) -> str:
    """Resolve an image reference for whichever artifact is being written.

    A `cid:` URL only means anything inside a MIME message. The HTML we save
    to disk is opened in a browser, where cid: resolves to nothing and the img
    collapses to zero height — a blank band where the cover should be.

    So: when the caller supplies real file paths (the bytes written next to the
    HTML), use those; otherwise emit cid: for the mail transport.
    """
    if file_paths and cid in file_paths:
        return file_paths[cid]
    return "cid:" + cid


def _section_head(head_kr: str, head_en: str) -> str:
    return f"""
      <tr>
        <td style="padding:38px 0 0 0;">
          <div style="font-family:{MONO};font-size:10px;line-height:16px;
               letter-spacing:0.24em;text-transform:uppercase;color:{ACCENT};
               padding-bottom:5px;">
            {head_en}
          </div>
          <div style="font-family:{SANS};font-size:14px;line-height:1.45;
               font-weight:700;letter-spacing:0.04em;color:{INK};">
            {head_kr}
          </div>
          <div style="padding-top:12px;border-bottom:1px solid {RULE};"></div>
        </td>
      </tr>"""


def render_email(articles: list[Article], issue: ComposedIssue,
                 issue_no: int, issue_date: datetime,
                 subtitle: str = "오직 하느님께",
                 images: dict | None = None,
                 file_paths: dict | None = None,
                 next_week: str = "") -> str:
    """Return a complete HTML email document."""
    date_kr = f"{issue_date.year}. {issue_date.month:02d}. {issue_date.day:02d}"
    email_titles = issue.titles_for("email")
    thumbs = (images or {}).get("thumbs", {}) or {}

    secs = split_sections(articles)
    pos = {id(a): i for i, a in enumerate(articles)}   # 0-based original position
    rendered_total = sum(len(secs[key]) for key, _, _ in SECTIONS)

    section_html = ""
    g = 0
    for key, head_kr, head_en in SECTIONS:
        if not secs.get(key):
            continue  # 빈 섹션은 헤더 없이 건너뛴다 (컨셉 쏠림 주 대비)
        bucket = secs.get(key) or []
        if not bucket:
            continue
        section_html += _section_head(head_kr, head_en)
        for a in bucket:
            g += 1
            p = pos[id(a)]
            section_html += _article_row(
                a, g, g == rendered_total,
                email_titles[p] if p < len(email_titles) else None,
                thumbs[p + 1][0] if (p + 1) in thumbs else None,
                file_paths,
            )

    # Preheader: shows in the inbox list. Uses hidden text, the standard trick.
    preheader = f"{issue.cover_line} — {issue.standfirst}"[:150]

    cover = (images or {}).get("cover")
    cover_html = ""
    masthead_html = ""
    if not cover:
        masthead_html = (
            '<tr><td style="padding:30px 0 0 0;">'
            '<div style="font-family:' + SERIF + ';font-size:46px;line-height:1.0;'
            'font-weight:700;letter-spacing:-0.01em;color:' + INK + ';">' + MASTHEAD + '</div>'
            '</td></tr>'
            '<tr><td style="padding:14px 0 0 0;">'
            '<div style="font-family:' + MONO + ';font-size:12px;line-height:18px;'
            'letter-spacing:0.3em;text-transform:uppercase;color:' + MUTED + ';">'
            + esc(subtitle) + '</div>'
            '</td></tr>'
        )

    if cover:
        cover_html = (
            '<tr><td style="padding:26px 0 0 0;">'
            '<img src="' + esc(_src(cover[0], file_paths)) + '" width="600" alt="" '
            'style="display:block;width:100%;max-width:600px;height:auto;border:0;'
            'outline:none;text-decoration:none;">'
            '</td></tr>'
        )

    # A cover image already states the cover line. Printing the same headline
    # again in a text block right below it is redundancy the reader sees at
    # once, so the headline/standfirst only render when there is NO cover.
    if cover:
        issue_text = ""
    else:
        issue_text = (
            '<div style="font-family:' + SERIF + ';font-size:40px;line-height:1.1;'
            'font-weight:700;letter-spacing:-0.02em;color:' + INK + ';padding:10px 0 12px;">'
            + esc(issue.cover_line) + '</div>'
            '<div style="font-family:' + SERIF + ';font-size:17px;line-height:1.6;'
            'color:#4A4038;">' + esc(issue.standfirst) + '</div>'
        )

    # 배너는 자동 생성 테마가 아니라 스탠드퍼스트를 따른다 —
    # 스탠드퍼스트는 cover.txt 2번째 줄로 고정할 수 있다 (2026-10-30 결정).
    banner_text = issue.standfirst or issue.theme

    # 에디터의 서두 — compose 가 비워두면(폴백 실패) 블록 자체가 사라진다.
    opening_html = ""
    if (issue.opening or "").strip():
        opening_html = (
            '<tr><td style="padding:24px 0 0 0;">'
            '<div style="font-family:' + MONO + ';font-size:10px;line-height:16px;'
            'letter-spacing:0.22em;text-transform:uppercase;color:' + MUTED + ';'
            'padding-bottom:10px;">EDITOR&#8217;S NOTE</div>'
            '<div style="font-family:' + SERIF + ';font-size:16px;line-height:1.75;'
            'color:#3A322A;">' + esc(issue.opening) + '</div>'
            '</td></tr>'
        )

    # ── footer: 피드백(선택) → 다음 주 예고(선택) → 발송 고지 ──────────
    footer_html = ""
    if FEEDBACK_URL:
        footer_html += (
            '<tr><td style="padding:40px 0 0 0;">'
            '<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">'
            '<tr><td align="center" style="padding:18px 10px;background:#E7DFD0;">'
            '<a href="' + esc(FEEDBACK_URL) + '" target="_blank" rel="noopener noreferrer" '
            'style="font-family:' + MONO + ';font-size:11px;line-height:18px;'
            'letter-spacing:0.18em;color:' + ACCENT + ';text-decoration:none;">'
            '이번 주 뉴스레터는 어때셨나요 &mdash; 편집장에게 한마디</a>'
            '</td></tr></table></td></tr>'
        )
    if (next_week or "").strip():
        footer_html += (
            '<tr><td style="padding:20px 0 0 0;">'
            '<div style="font-family:' + SERIF + ';font-size:14px;line-height:1.6;'
            'color:#4A4038;">다음 주 &mdash; ' + esc(next_week) + '</div>'
            '</td></tr>'
        )
    footer_html += (
        '<tr><td style="padding:14px 0 0 0;">'
        '<div style="font-family:' + MONO + ';font-size:10px;line-height:16px;'
        'letter-spacing:0.12em;color:' + MUTED + ';">'
        '이 메일은 발행인 본인에게만 발송됩니다. 발송을 멈추려면 저장소의 Actions 스케줄을 끄세요.'
        '</div></td></tr>'
    )

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<title>Soli Deo &mdash; Vol. {issue_no:02d}</title>
</head>
<body style="margin:0;padding:0;background:{PAPER};">
<div style="display:none;font-size:1px;color:{PAPER};line-height:1px;max-height:0;
     max-width:0;opacity:0;overflow:hidden;">{esc(preheader)}</div>

<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
       style="background:{PAPER};margin:0;padding:0;">
  <tr>
    <td align="center" style="padding:34px 16px 44px 16px;">

      <table role="presentation" cellpadding="0" cellspacing="0" border="0"
             width="600" style="width:600px;max-width:600px;background:{PAPER};">

        <!-- ── issue strip ─────────────────────────────────────── -->
        <tr>
          <td style="padding:0 0 14px 0;border-bottom:2px solid {ACCENT};">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="font-family:{MONO};font-size:11px;letter-spacing:0.2em;
                    text-transform:uppercase;color:{MUTED};">
                  {date_kr}
                </td>
                <td align="right" style="font-family:{MONO};font-size:11px;
                    letter-spacing:0.16em;text-transform:uppercase;color:{MUTED};">
                  SEOUL
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- ── masthead ────────────────────────────────────────── -->
        <!--
          A cover photograph already carries the masthead, so the text
          masthead above the image is skipped when a cover exists — the exact
          duplication the previous edition learned to avoid.
        -->
        {masthead_html}

        {cover_html}

        <!-- ── the issue's banner ──────────────────────────────── -->
        <tr>
          <td style="padding:26px 0 0 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="background:#E7DFD0;border-left:3px solid {ACCENT};">
              <tr>
                <td style="padding:20px 24px 20px 24px;">
                  <div style="font-family:{MONO};font-size:10px;line-height:16px;
                       letter-spacing:0.22em;text-transform:uppercase;color:{ACCENT};">
                    이번 호 &middot; {esc(banner_text)}
                  </div>
                  {issue_text}
                </td>
              </tr>
            </table>
          </td>
        </tr>

        {opening_html}

        <!-- ── sections ────────────────────────────────────────── -->
        <tr>
          <td style="padding:6px 0 0 0;"></td>
        </tr>
        {section_html}

        {footer_html}

        <!-- ── colophon ────────────────────────────────────────── -->
        <tr>
          <td style="padding:34px 0 0 0;border-top:1px solid {RULE};">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="padding:20px 0 0 0;font-family:{MONO};font-size:10px;
                    line-height:17px;letter-spacing:0.16em;text-transform:uppercase;
                    color:{MUTED};">
                  Soli Deo &mdash; {esc(subtitle)}<br>
                  {ARRIVAL_LINE}
                </td>
                <td align="right" style="padding:20px 0 0 0;font-family:{MONO};
                    font-size:10px;line-height:17px;letter-spacing:0.16em;
                    text-transform:uppercase;color:{MUTED};">
                  {DESK_LABEL} &middot; VOL. {issue_no:02d}
                </td>
              </tr>
            </table>
          </td>
        </tr>

      </table>

    </td>
  </tr>
</table>
</body>
</html>"""
