"""HTML email & responsive web magazine rendering for Soli Deo.

Palette (aged parchment cream contemplative monograph):
  paper   #F0E9DC    surface #E5DCCB    mat   #E9E1D2
  ink     #231B15    body    #41362D    muted #7A6E60    rule #D3C8B4
  default accent  #5C3649  (Deep Plum — Advent / Lent)

Optional `season:` line in `cover.txt` overrides the accent:
  - 대림 / 사순  -> #5C3649 (Deep Plum)
  - 연중         -> #465643 (Monastic Olive)
  - 성탄 / 부활  -> #8E6B36 (Antique Gold)
  - 장미 / 가우데테 / 레타레 -> #7D4457 (Gaudete Rose)

Exports:
  - split_sections(articles, lead_locked=False)
  - resolve_season(season)
  - render_email(...)       Fluid 600px table-based HTML email with inline styles.
  - render_reader_web(...)  Full responsive browser monograph edition for GitHub Pages.
"""

from __future__ import annotations

import html
import re
from datetime import date, datetime

from .collect import Article
from .compose import ComposedIssue
from .override import clean_cover_line, split_cover_lines
from .tone import topic_label

PAPER = "#F0E9DC"
SURFACE = "#E5DCCB"
MAT = "#E9E1D2"
INK = "#231B15"
BODY = "#41362D"
MUTED = "#7A6E60"
RULE = "#D3C8B4"
ACCENT = "#5C3649"

SITE_HOME = "https://iam10chung-cloud.github.io/soli-deo-digest/"
MASTHEAD = "Soli Deo"
DESK_LABEL = "SOLI DEO DESK"
ARRIVAL_LINE = "매주 토요일에 만나 볼 수 있습니다"
# 구글폼 등 피드백 주소를 입력하면 하단에 독자 의견 블록이 표시됩니다.
FEEDBACK_URL = ""

SERIF = "'AppleMyungjo', 'NanumMyeongjo', 'Batang', Georgia, 'Times New Roman', serif"
SANS = "'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', Arial, sans-serif"
MONO = "'IBM Plex Mono', 'SFMono-Regular', Consolas, 'Courier New', monospace"

_WEEKDAYS_EN = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
_WEEKDAYS_KR = ("월", "화", "수", "목", "금", "토", "일")
_ROMAN = ("I", "II", "III", "IV")

# (key, 한글 제목, 영문 킥커) — 순서가 곧 발행면의 순서입니다.
SECTIONS = (
    ("theme", "이주의 메인 테마", "THEME PICK"),
    ("society", "시선과 생각", "SOCIETY &amp; CHURCH"),
    ("spirit", "영성과 삶", "SPIRITUALITY &amp; LIFE"),
)

SOURCE_KR: dict[str, str] = {
    "catholictimes.org": "가톨릭신문",
    "catholicnews.co.kr": "가톨릭뉴스 지금여기",
    "news.cpbc.co.kr": "가톨릭평화신문",
    "cpbc.co.kr": "가톨릭평화방송",
    "vaticannews.va": "바티칸뉴스",
    "catholic.or.kr": "굿뉴스",
    "cbck.or.kr": "한국천주교주교회의",
    "beopbo.com": "법보신문",
    "san.chosun.com": "월간산",
    "chosun.com": "조선일보",
    "traveldaily.co.kr": "트래블데일리",
    "idomin.com": "경남도민일보",
    "press.todayan.com": "투데이안",
    "ntoday.co.kr": "뉴스투데이",
    "fnnews.com": "파이낸셜뉴스",
    "greened.kr": "녹색경제신문",
    "jbnews.com": "중부매일",
    "kr.acrofan.com": "아크로팬",
    "news1.kr": "뉴스1",
    "newsis.com": "뉴시스",
    "yna.co.kr": "연합뉴스",
    "hani.co.kr": "한겨레",
    "khan.co.kr": "경향신문",
    "joongang.co.kr": "중앙일보",
    "donga.com": "동아일보",
    "hankookilbo.com": "한국일보",
    "insidevina.com": "인사이드비나",
    "sortiraparis.com": "소르티르 아 파리",
}


def resolve_season(season: str = "") -> tuple[str, str, str]:
    """Map an optional `season:` string to (accent_hex, accent_soft_hex, badge_label)."""
    key = (season or "").strip().lower()
    if not key:
        return "#5C3649", "#7E566A", ""
    if any(k in key for k in ("장미", "가우데테", "레타레", "gaudete", "laetare", "rose")):
        return "#7D4457", "#9C6578", "장미 주일"
    if any(k in key for k in ("대림", "advent")):
        return "#5C3649", "#7E566A", "대림 시기"
    if any(k in key for k in ("사순", "lent")):
        return "#5C3649", "#7E566A", "사순 시기"
    if any(k in key for k in ("연중", "ordinary", "녹색", "green", "olive")):
        return "#465643", "#647860", "연중 시기"
    if any(k in key for k in ("성탄", "christmas", "xmas", "nativity")):
        return "#8E6B36", "#AA8852", "성탄 시기"
    if any(k in key for k in ("부활", "easter", "gold")):
        return "#8E6B36", "#AA8852", "부활 시기"
    return "#5C3649", "#7E566A", (season or "").strip()


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def _format_source(a: Article) -> str:
    dom = (getattr(a, "source_domain", "") or "").strip().lower()
    dom = re.sub(r"^https?://", "", dom).split("/")[0]
    for prefix in ("www.", "m.", "mobile."):
        if dom.startswith(prefix):
            dom = dom[len(prefix):]
    if dom in SOURCE_KR:
        return SOURCE_KR[dom]
    for key, label in SOURCE_KR.items():
        if dom.endswith("." + key):
            return label
    if dom:
        return dom
    return (getattr(a, "source_name", "") or "").strip() or "외부 기사"


def _cover_lines_html(raw: str) -> str:
    lines = split_cover_lines(raw, max_lines=3)
    if not lines:
        return ""
    return "<br>".join(esc(ln) for ln in lines)


def _is_concept(a: Article) -> bool:
    """컨셉 검색(concept.txt)으로 들어온 기사인지 — 소스명 접두어로 판별한다."""
    return (a.source_name or "").startswith("컨셉")


def split_sections(
    articles: list[Article],
    lead_locked: bool = False,
) -> dict[str, list[Article]]:
    """기사를 3개 섹션에 나눠 담는다 (기본 각 2건, 컨셉 영성 기사는 최대 4건).

    `lead_locked=True` 이면 `cover.txt`의 `lead:`로 고정된 0번 기사를
    반드시 `theme`(이주의 메인 테마)의 첫 번째(01번) 자리에 배치한다.
    """
    out: dict[str, list[Article]] = {key: [] for key, _, _ in SECTIONS}
    if not articles:
        return out
    order = sorted(range(len(articles)), key=lambda i: -articles[i].tone_score)
    if lead_locked:
        order = [0] + [i for i in order if i != 0]
    theme_ids = set(order[:2])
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


def _src(cid: str, file_paths: dict | None) -> str:
    if file_paths and cid in file_paths:
        return file_paths[cid]
    return "cid:" + cid


def _pick_web_cover(images: dict | None, file_paths: dict | None) -> tuple[str, bool]:
    if file_paths and file_paths.get("__cover_clean__"):
        return file_paths["__cover_clean__"], True
    cov_clean = (images or {}).get("cover_clean")
    if cov_clean:
        return _src(cov_clean[0], file_paths), True
    cov = (images or {}).get("cover")
    if cov:
        return _src(cov[0], file_paths), False
    return "", False


def _email_section_head(roman: str, head_kr: str, head_en: str, accent: str) -> str:
    return f"""
      <tr>
        <td style="padding:36px 0 0 0;">
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                 style="border-top:1px solid {INK};border-bottom:1px solid {RULE};">
            <tr>
              <td style="padding:11px 0;">
                <div style="font-family:{MONO};font-size:10px;line-height:15px;
                     letter-spacing:0.22em;text-transform:uppercase;color:{accent};
                     padding-bottom:3px;">
                  {roman} &nbsp;&middot;&nbsp; {head_en}
                </div>
                <div style="font-family:{SANS};font-size:13.5px;line-height:1.4;
                     font-weight:700;letter-spacing:0.03em;color:{INK};">
                  {head_kr}
                </div>
              </td>
            </tr>
          </table>
        </td>
      </tr>"""


def _email_lead_row(a: Article, title: str, accent: str, last_in_sec: bool) -> str:
    note = (a.digest_note or "").strip()
    note_html = ""
    if note:
        note_html = (
            f'<div style="font-family:{SERIF};font-size:15px;line-height:1.74;'
            f'color:{BODY};padding-bottom:12px;word-break:keep-all;">{esc(note)}</div>'
        )
    source = esc(_format_source(a))
    tlabel = esc(topic_label(a.topic))
    bot_pad = "8px" if last_in_sec else "14px"
    return f"""
      <tr>
        <td style="padding:18px 0 {bot_pad} 0;">
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                 style="background:{SURFACE};border:1px solid {RULE};border-left:3px solid {accent};">
            <tr>
              <td class="pad-card" style="padding:22px 24px 22px 24px;">
                <div style="font-family:{MONO};font-size:10px;line-height:15px;
                     letter-spacing:0.2em;text-transform:uppercase;color:{accent};
                     font-weight:bold;padding-bottom:8px;">
                  01 &nbsp;&middot;&nbsp; LEAD READING &nbsp;&middot;&nbsp; {tlabel}
                </div>
                <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer"
                   style="text-decoration:none;color:{INK};">
                  <div class="h-lead" style="font-family:{SERIF};font-size:22px;line-height:1.36;
                       font-weight:700;letter-spacing:-0.015em;color:{INK};
                       padding-bottom:10px;word-break:keep-all;">
                    {esc(title)}
                  </div>
                </a>
                {note_html}
                <div style="font-family:{SANS};font-size:12px;line-height:18px;color:{MUTED};">
                  {source} &nbsp;&middot;&nbsp;
                  <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer"
                     style="color:{accent};font-weight:700;text-decoration:none;
                     border-bottom:1px solid {accent};padding-bottom:1px;">기사 읽기 &rarr;</a>
                </div>
              </td>
            </tr>
          </table>
        </td>
      </tr>"""


def _email_article_row(
    a: Article,
    index: int,
    last_in_sec: bool,
    title: str,
    accent: str,
    accent_soft: str,
) -> str:
    border = "" if last_in_sec else f"border-bottom:1px solid {RULE};"
    bot_pad = "8px" if last_in_sec else "22px"
    note = (a.digest_note or "").strip()
    note_html = ""
    if note:
        note_html = (
            f'<div style="font-family:{SERIF};font-size:14.5px;line-height:1.72;'
            f'color:{BODY};padding-bottom:10px;word-break:keep-all;">{esc(note)}</div>'
        )
    source = esc(_format_source(a))
    tlabel = esc(topic_label(a.topic))
    return f"""
      <tr>
        <td style="padding:22px 0 {bot_pad} 0;{border}">
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td width="38" valign="top" style="padding:3px 0 0 0;
                  font-family:Georgia, 'Times New Roman', serif;font-size:16px;
                  line-height:20px;font-style:italic;color:{accent};">
                {index:02d}
              </td>
              <td valign="top">
                <div style="font-family:{MONO};font-size:10px;line-height:15px;
                     letter-spacing:0.18em;text-transform:uppercase;color:{MUTED};
                     padding-bottom:6px;">
                  {tlabel}
                </div>
                <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer"
                   style="text-decoration:none;color:{INK};">
                  <div class="h-item" style="font-family:{SERIF};font-size:19.5px;line-height:1.38;
                       font-weight:700;letter-spacing:-0.01em;color:{INK};
                       padding-bottom:8px;word-break:keep-all;">
                    {esc(title)}
                  </div>
                </a>
                {note_html}
                <div style="font-family:{SANS};font-size:12px;line-height:18px;color:{MUTED};">
                  {source} &nbsp;&middot;&nbsp;
                  <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer"
                     style="color:{accent};text-decoration:none;
                     border-bottom:1px solid {accent_soft};padding-bottom:1px;">원문 보기 &rarr;</a>
                </div>
              </td>
            </tr>
          </table>
        </td>
      </tr>"""


def render_email(
    articles: list[Article],
    issue: ComposedIssue,
    issue_no: int,
    issue_date: datetime | date,
    subtitle: str = "오직 하느님께",
    images: dict | None = None,
    file_paths: dict | None = None,
    next_week: str = "",
    web_url: str = "",
    season: str = "",
    lead_locked: bool = False,
) -> str:
    """Return a fluid 600px table-based HTML email document for Soli Deo."""
    accent, accent_soft, season_badge = resolve_season(season)
    date_kr = f"{issue_date.year}. {issue_date.month:02d}. {issue_date.day:02d}"
    wd_en = _WEEKDAYS_EN[issue_date.weekday()]
    email_titles = issue.titles_for("email") if hasattr(issue, "titles_for") else []

    secs = split_sections(articles, lead_locked=lead_locked)
    pos = {id(a): i for i, a in enumerate(articles)}

    section_html = ""
    g = 0
    sec_num = 0
    for key, head_kr, head_en in SECTIONS:
        bucket = secs.get(key) or []
        if not bucket:
            continue
        roman = _ROMAN[sec_num] if sec_num < len(_ROMAN) else str(sec_num + 1)
        sec_num += 1
        section_html += _email_section_head(roman, head_kr, head_en, accent)
        for bi, a in enumerate(bucket):
            g += 1
            p = pos[id(a)]
            title = (
                (email_titles[p] if p < len(email_titles) and email_titles[p] else None)
                or a.korean_title
                or a.title
            )
            last_in_sec = bi == len(bucket) - 1
            if g == 1:
                section_html += _email_lead_row(a, title, accent, last_in_sec)
            else:
                section_html += _email_article_row(a, g, last_in_sec, title, accent, accent_soft)

    clean_title = clean_cover_line(issue.cover_line)
    banner_text = (issue.standfirst or issue.theme or "").strip()
    preheader = f"{clean_title} — {banner_text}"[:150] if banner_text else clean_title[:150]

    top_web_link = ""
    if web_url:
        top_web_link = (
            f'<a href="{esc(web_url)}" target="_blank" rel="noopener noreferrer" '
            f'style="font-family:{SANS};font-size:11px;color:{MUTED};'
            f'text-decoration:none;border-bottom:1px solid {RULE};padding-bottom:1px;">'
            f'웹 매거진으로 보기 &#8599;</a>'
        )

    season_cell = f" &nbsp;&middot;&nbsp; {esc(season_badge)}" if season_badge else ""

    cover = (images or {}).get("cover")
    masthead_html = ""
    cover_html = ""
    if cover:
        cover_img = (
            f'<img src="{esc(_src(cover[0], file_paths))}" width="578" '
            f'alt="{esc(clean_title or MASTHEAD)}" '
            f'style="display:block;width:100%;max-width:578px;height:auto;border:0;'
            f'outline:none;text-decoration:none;">'
        )
        if web_url:
            cover_img = (
                f'<a href="{esc(web_url)}" target="_blank" rel="noopener noreferrer" '
                f'style="text-decoration:none;display:block;">{cover_img}</a>'
            )
        # Gallery mat frame gives Soli Deo a quiet print-plate silhouette distinct from LIFE &.
        cover_html = f"""
        <tr>
          <td style="padding:22px 0 0 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="background:{MAT};border:1px solid {RULE};">
              <tr>
                <td class="mat-pad" style="padding:10px;">
                  {cover_img}
                </td>
              </tr>
            </table>
          </td>
        </tr>"""
    else:
        masthead_html = f"""
        <tr>
          <td align="center" style="padding:30px 0 18px 0;">
            <div style="font-family:{MONO};font-size:11px;color:{accent};padding-bottom:8px;">&#10022;</div>
            <div style="font-family:Georgia, 'Times New Roman', serif;font-size:44px;line-height:1.0;
                 font-weight:700;letter-spacing:0.04em;color:{INK};">{MASTHEAD}</div>
            <div style="font-family:{SERIF};font-size:13px;letter-spacing:0.24em;
                 color:{MUTED};padding-top:10px;">{esc(subtitle)}</div>
          </td>
        </tr>"""

    fallback_headline = ""
    if not cover and clean_title:
        fallback_headline = (
            f'<div style="font-family:{SERIF};font-size:27px;line-height:1.3;font-weight:700;'
            f'letter-spacing:-0.015em;color:{INK};padding:6px 0 12px 0;word-break:keep-all;">'
            f'{_cover_lines_html(issue.cover_line)}</div>'
        )

    banner_html = ""
    if banner_text or fallback_headline:
        bt_inner = ""
        if banner_text:
            bt_inner = (
                f'<div style="font-family:{SERIF};font-size:15.5px;line-height:1.78;'
                f'color:{BODY};word-break:keep-all;">{esc(banner_text)}</div>'
            )
        banner_html = f"""
        <tr>
          <td style="padding:20px 0 0 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="background:{SURFACE};border-top:1px solid {RULE};border-bottom:1px solid {RULE};">
              <tr>
                <td align="center" class="pad-card" style="padding:22px 28px 22px 28px;">
                  <div style="font-family:{MONO};font-size:10px;line-height:15px;
                       letter-spacing:0.22em;text-transform:uppercase;color:{accent};
                       padding-bottom:8px;">
                    &#10022; &nbsp; 이번 호 &nbsp; &#10022;
                  </div>
                  {fallback_headline}
                  {bt_inner}
                </td>
              </tr>
            </table>
          </td>
        </tr>"""

    opening_text = (getattr(issue, "opening", "") or "").strip()
    opening_html = ""
    if opening_text:
        opening_html = f"""
        <tr>
          <td style="padding:28px 0 4px 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="border-left:2px solid {accent};">
              <tr>
                <td style="padding:2px 0 2px 18px;">
                  <div style="font-family:{MONO};font-size:10px;line-height:15px;
                       letter-spacing:0.22em;text-transform:uppercase;color:{accent};
                       padding-bottom:8px;">EDITOR&#8217;S NOTE</div>
                  <div style="font-family:{SERIF};font-size:15.5px;line-height:1.85;
                       color:{BODY};word-break:keep-all;">{esc(opening_text)}</div>
                </td>
              </tr>
            </table>
          </td>
        </tr>"""

    footer_extras = ""
    if FEEDBACK_URL:
        footer_extras += f"""
        <tr>
          <td style="padding:36px 0 0 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="background:{SURFACE};border:1px solid {RULE};">
              <tr>
                <td align="center" style="padding:16px 14px;">
                  <a href="{esc(FEEDBACK_URL)}" target="_blank" rel="noopener noreferrer"
                     style="font-family:{SANS};font-size:12.5px;color:{accent};
                     font-weight:600;text-decoration:none;">
                    이번 주 뉴스레터는 어떠셨나요 &mdash; 편집장에게 한마디 &rarr;
                  </a>
                </td>
              </tr>
            </table>
          </td>
        </tr>"""

    next_week_clean = (next_week or "").strip()
    if next_week_clean:
        footer_extras += f"""
        <tr>
          <td style="padding:30px 0 0 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="background:{SURFACE};border-top:1px solid {RULE};border-bottom:1px solid {RULE};">
              <tr>
                <td align="center" class="pad-card" style="padding:18px 24px;">
                  <div style="font-family:{MONO};font-size:10px;letter-spacing:0.22em;
                       text-transform:uppercase;color:{accent};padding-bottom:6px;">
                    NEXT WEEK &nbsp;&middot;&nbsp; 다음 주 예고
                  </div>
                  <div style="font-family:{SERIF};font-size:14.5px;line-height:1.7;
                       color:{BODY};word-break:keep-all;">{esc(next_week_clean)}</div>
                </td>
              </tr>
            </table>
          </td>
        </tr>"""

    footer_cta = ""
    if web_url:
        footer_cta = (
            f'<div style="padding-top:10px;">'
            f'<a href="{esc(web_url)}" target="_blank" rel="noopener noreferrer" '
            f'style="font-family:{SANS};font-size:11.5px;color:{accent};font-weight:600;'
            f'text-decoration:none;border-bottom:1px solid {accent};padding-bottom:1px;">'
            f'웹 매거진으로 차분히 읽기 &#8599;</a>'
            f' &nbsp;&middot;&nbsp; '
            f'<a href="{SITE_HOME}" target="_blank" rel="noopener noreferrer" '
            f'style="font-family:{SANS};font-size:11.5px;color:{MUTED};text-decoration:none;">'
            f'가판대 보기</a>'
            f'</div>'
        )

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>Soli Deo Vol. {issue_no:02d} &middot; {esc(clean_title or subtitle)}</title>
<style>
  @media only screen and (max-width: 620px) {{
    .outer-pad {{ padding: 18px 12px 34px 12px !important; }}
    .pad-card {{ padding: 18px 18px 18px 18px !important; }}
    .mat-pad {{ padding: 7px !important; }}
    .h-lead {{ font-size: 20px !important; line-height: 1.38 !important; }}
    .h-item {{ font-size: 18px !important; line-height: 1.4 !important; }}
  }}
</style>
</head>
<body style="margin:0;padding:0;background:{PAPER};color:{INK};-webkit-text-size-adjust:100%;">
<div style="display:none;font-size:1px;color:{PAPER};line-height:1px;max-height:0;
     max-width:0;opacity:0;overflow:hidden;">{esc(preheader)}</div>

<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
       style="background:{PAPER};margin:0;padding:0;">
  <tr>
    <td align="center" class="outer-pad" style="padding:30px 16px 48px 16px;">

      <table role="presentation" cellpadding="0" cellspacing="0" border="0"
             width="600" style="width:100%;max-width:600px;background:{PAPER};">

        <!-- utility bar -->
        <tr>
          <td style="padding:0 0 10px 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="font-family:{SERIF};font-size:11.5px;letter-spacing:0.12em;
                    color:{MUTED};">
                  &#10022; &nbsp;{esc(subtitle)}
                </td>
                <td align="right">{top_web_link}</td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- issue strip -->
        <tr>
          <td style="padding:11px 0;border-top:1px solid {INK};border-bottom:2px solid {accent};">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="font-family:{MONO};font-size:11px;letter-spacing:0.2em;
                    text-transform:uppercase;color:{accent};font-weight:bold;">
                  VOL. {issue_no:02d}{season_cell}
                </td>
                <td align="right" style="font-family:{MONO};font-size:11px;
                    letter-spacing:0.14em;text-transform:uppercase;color:{MUTED};">
                  {date_kr} ({wd_en}) &nbsp;&middot;&nbsp; SEOUL
                </td>
              </tr>
            </table>
          </td>
        </tr>

        {masthead_html}
        {cover_html}
        {banner_html}
        {opening_html}
        {section_html}
        {footer_extras}

        <!-- colophon -->
        <tr>
          <td style="padding:38px 0 0 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="border-top:1px solid {RULE};">
              <tr>
                <td align="center" style="padding:24px 0 0 0;font-family:{SANS};font-size:11.5px;
                    line-height:1.8;color:{MUTED};">
                  <div style="font-family:Georgia, 'Times New Roman', serif;font-size:16px;
                       color:{INK};letter-spacing:0.06em;padding-bottom:4px;">
                    {MASTHEAD}
                  </div>
                  {esc(subtitle)} &nbsp;&middot;&nbsp; {ARRIVAL_LINE}<br>
                  <span style="font-family:{MONO};font-size:10px;letter-spacing:0.16em;">
                    {DESK_LABEL} &middot; VOL. {issue_no:02d}
                  </span>
                  {footer_cta}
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


def render_reader_web(
    articles: list[Article],
    issue: ComposedIssue,
    issue_no: int,
    issue_date: datetime | date,
    subtitle: str = "오직 하느님께",
    images: dict | None = None,
    file_paths: dict | None = None,
    next_week: str = "",
    web_url: str = "",
    season: str = "",
    lead_locked: bool = False,
) -> str:
    """Return a full responsive web monograph edition for Soli Deo."""
    del web_url
    accent, accent_soft, season_badge = resolve_season(season)
    date_kr = f"{issue_date.year}. {issue_date.month:02d}. {issue_date.day:02d}"
    wd_kr = _WEEKDAYS_KR[issue_date.weekday()]
    web_titles = issue.titles_for("web") if hasattr(issue, "titles_for") else []

    secs = split_sections(articles, lead_locked=lead_locked)
    pos = {id(a): i for i, a in enumerate(articles)}
    ordered_titles: list[str] = []
    toc_rows: list[str] = []
    sec_blocks: list[str] = []

    g = 0
    sec_num = 0
    for key, head_kr, head_en in SECTIONS:
        bucket = secs.get(key) or []
        if not bucket:
            continue
        roman = _ROMAN[sec_num] if sec_num < len(_ROMAN) else str(sec_num + 1)
        sec_num += 1
        items_html: list[str] = []
        for a in bucket:
            g += 1
            p = pos[id(a)]
            t = (
                (web_titles[p] if p < len(web_titles) and web_titles[p] else None)
                or a.korean_title
                or a.title
            )
            ordered_titles.append(t)
            toc_rows.append(
                f'        <li><a href="#reading-{g:02d}"><span class="toc-num">{g:02d}</span>'
                f'<span class="toc-sec">{head_kr}</span>'
                f'<span class="toc-title">{esc(t)}</span></a></li>'
            )
            note = (a.digest_note or "").strip()
            note_html = f'<p class="entry-note">{esc(note)}</p>' if note else ""
            tlabel = esc(topic_label(a.topic))
            source = esc(_format_source(a))
            if g == 1:
                items_html.append(f"""      <article class="entry entry-lead" id="reading-{g:02d}">
        <div class="entry-kicker">01 &middot; LEAD READING &middot; {tlabel}</div>
        <h3 class="entry-title"><a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">{esc(t)}</a></h3>
        {note_html}
        <div class="entry-meta">
          <span>{source}</span>
          <a class="read-link" href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">원문 기사 읽기 &#8599;</a>
        </div>
      </article>""")
            else:
                items_html.append(f"""      <article class="entry" id="reading-{g:02d}">
        <div class="entry-num" aria-hidden="true">{g:02d}</div>
        <div class="entry-body">
          <div class="entry-kicker">{tlabel}</div>
          <h3 class="entry-title"><a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">{esc(t)}</a></h3>
          {note_html}
          <div class="entry-meta">
            <span>{source}</span>
            <a class="read-link" href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">원문 보기 &#8599;</a>
          </div>
        </div>
      </article>""")

        sec_blocks.append(f"""    <section class="journal-section" aria-label="{head_kr}">
      <header class="sec-head">
        <div class="sec-en">{roman} &middot; {head_en}</div>
        <h2 class="sec-kr">{head_kr}</h2>
      </header>
{chr(10).join(items_html)}
    </section>""")

    clean_title = clean_cover_line(issue.cover_line) or f"Soli Deo Vol. {issue_no:02d}"
    hero_title_html = _cover_lines_html(issue.cover_line or clean_title)
    standfirst = (issue.standfirst or issue.theme or "").strip()
    cover_src, _ = _pick_web_cover(images, file_paths)
    toc_meta = " || ".join(ordered_titles[:3])
    season_pill = f'<span class="season-dot">&middot;</span><span class="season-name">{esc(season_badge)}</span>' if season_badge else ""

    plate_html = ""
    if cover_src:
        plate_html = f"""
      <figure class="cover-mat">
        <img src="{esc(cover_src)}" alt="{esc(clean_title)}" loading="eager">
      </figure>"""

    stand_html = f'<p class="cover-stand">{esc(standfirst)}</p>' if standfirst else ""

    opening_text = (getattr(issue, "opening", "") or "").strip()
    opening_html = ""
    if opening_text:
        opening_html = f"""
    <section class="editors-note" aria-label="편집장의 글">
      <div class="note-kicker">&#10022; &nbsp; EDITOR&#8217;S NOTE &nbsp; &#10022;</div>
      <p class="note-text">{esc(opening_text)}</p>
    </section>"""

    next_week_clean = (next_week or "").strip()
    next_html = ""
    if next_week_clean:
        next_html = f"""
    <aside class="next-band" aria-label="다음 주 예고">
      <div class="next-kicker">NEXT WEEK &middot; 다음 주 예고</div>
      <p class="next-copy">{esc(next_week_clean)}</p>
    </aside>"""

    feedback_html = ""
    if FEEDBACK_URL:
        feedback_html = f"""
    <div class="feedback-wrap">
      <a class="feedback-link" href="{esc(FEEDBACK_URL)}" target="_blank" rel="noopener noreferrer">
        이번 주 뉴스레터는 어떠셨나요 &mdash; 편집장에게 한마디 &rarr;
      </a>
    </div>"""

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Soli Deo Vol. {issue_no:02d} &mdash; {esc(clean_title)}</title>
<meta name="description" content="{esc(standfirst or clean_title)}">
<meta name="mag-brand" content="Soli Deo">
<meta name="mag-no" content="Vol. {issue_no:02d}">
<meta name="mag-date" content="{date_kr}">
<meta name="mag-title" content="{esc(clean_title)}">
<meta name="mag-standfirst" content="{esc(standfirst)}">
<meta name="mag-cover" content="{esc(cover_src)}">
<meta name="mag-season" content="{esc(season_badge)}">
<meta name="mag-accent" content="{accent}">
<meta name="mag-count" content="{g}">
<meta name="mag-toc" content="{esc(toc_meta)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;0,700;1,500&family=Gowun+Batang:wght@400;700&family=IBM+Plex+Mono:wght@400;500&family=Noto+Sans+KR:wght@400;500;600&family=Noto+Serif+KR:wght@400;600;700&display=swap" rel="stylesheet">
<style>
  @font-face {{
    font-family: 'NanumMyeongjoLocal';
    src: url('../fonts/NanumMyeongjo-Regular.woff2') format('woff2');
    font-weight: 400;
    font-style: normal;
    font-display: swap;
  }}
  @font-face {{
    font-family: 'NanumMyeongjoLocal';
    src: url('../fonts/NanumMyeongjo-Bold.woff2') format('woff2');
    font-weight: 700;
    font-style: normal;
    font-display: swap;
  }}
  :root {{
    --paper: {PAPER};
    --surface: {SURFACE};
    --mat: {MAT};
    --ink: {INK};
    --body: {BODY};
    --muted: {MUTED};
    --rule: {RULE};
    --accent: {accent};
    --accent-soft: {accent_soft};
    --display: 'Cormorant Garamond', 'Noto Serif KR', 'NanumMyeongjoLocal', Georgia, serif;
    --serif: 'Gowun Batang', 'Noto Serif KR', 'NanumMyeongjoLocal', 'AppleMyungjo', Georgia, serif;
    --heading: 'Noto Serif KR', 'NanumMyeongjoLocal', 'Gowun Batang', Georgia, serif;
    --sans: 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif;
    --mono: 'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
  }}
  *, *::before, *::after {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; background: var(--paper); }}
  body {{
    margin: 0;
    background: var(--paper);
    color: var(--ink);
    font-family: var(--serif);
    -webkit-font-smoothing: antialiased;
    text-rendering: optimizeLegibility;
  }}
  a {{ color: inherit; }}

  /* Sticky chrome */
  .topbar {{
    position: sticky;
    top: 0;
    z-index: 20;
    background: rgba(240, 233, 220, 0.93);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--rule);
  }}
  .topbar-inner {{
    max-width: 860px;
    margin: 0 auto;
    padding: 12px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }}
  .back-link {{
    font-family: var(--sans);
    font-size: 12.5px;
    color: var(--muted);
    text-decoration: none;
    transition: color 0.15s ease;
  }}
  .back-link:hover {{ color: var(--accent); }}
  .top-brand {{
    font-family: var(--display);
    font-size: 21px;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-decoration: none;
    color: var(--ink);
  }}
  .top-issue {{
    font-family: var(--mono);
    font-size: 11px;
    letter-spacing: 0.12em;
    color: var(--muted);
  }}

  /* Page container */
  .page {{
    max-width: 820px;
    margin: 0 auto;
    padding: 40px 24px 88px;
  }}

  /* Centered monograph cover */
  .cover-header {{
    text-align: center;
    padding-bottom: 36px;
    border-bottom: 1px solid var(--rule);
  }}
  .cover-meta {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    font-family: var(--mono);
    font-size: 11px;
    letter-spacing: 0.18em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 18px;
    flex-wrap: wrap;
    justify-content: center;
  }}
  .meta-vol {{ color: var(--accent); font-weight: 500; }}
  .season-name {{ font-family: var(--sans); letter-spacing: 0.06em; color: var(--accent); font-weight: 500; }}
  .wordmark {{
    font-family: var(--display);
    font-size: clamp(3rem, 7.5vw, 5rem);
    font-weight: 600;
    line-height: 0.96;
    letter-spacing: 0.06em;
    color: var(--ink);
    margin: 0;
  }}
  .subtitle {{
    font-family: var(--serif);
    font-size: 0.92rem;
    letter-spacing: 0.28em;
    color: var(--muted);
    margin: 10px 0 0;
  }}
  .ornament {{
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 14px;
    margin: 22px auto 28px;
    max-width: 240px;
    color: var(--accent);
    font-size: 11px;
  }}
  .ornament::before, .ornament::after {{
    content: "";
    flex: 1;
    height: 1px;
    background: var(--rule);
  }}
  .cover-mat {{
    margin: 0 auto 30px;
    padding: clamp(10px, 2vw, 20px);
    background: var(--mat);
    border: 1px solid var(--rule);
    box-shadow: 0 10px 30px rgba(35, 27, 21, 0.06);
  }}
  .cover-mat img {{
    width: 100%;
    aspect-ratio: 16 / 10;
    object-fit: cover;
    display: block;
  }}
  .cover-title {{
    margin: 0 auto;
    font-family: var(--heading);
    font-size: clamp(1.6rem, 3.6vw, 2.55rem);
    font-weight: 700;
    line-height: 1.32;
    letter-spacing: -0.02em;
    color: var(--ink);
    max-width: 17em;
    word-break: keep-all;
    overflow-wrap: break-word;
    text-wrap: balance;
  }}
  .cover-stand {{
    margin: 18px auto 0;
    font-family: var(--serif);
    font-size: 1.03rem;
    line-height: 1.88;
    color: var(--body);
    max-width: 34em;
    word-break: keep-all;
  }}

  /* Contents ledger */
  .toc-box {{
    max-width: 680px;
    margin: 34px auto 0;
    padding: 22px 26px;
    background: var(--surface);
    border-top: 1px solid var(--rule);
    border-bottom: 1px solid var(--rule);
  }}
  .toc-label {{
    font-family: var(--mono);
    font-size: 10px;
    letter-spacing: 0.24em;
    text-transform: uppercase;
    color: var(--accent);
    text-align: center;
    margin-bottom: 14px;
  }}
  .toc-list {{
    list-style: none;
    margin: 0;
    padding: 0;
  }}
  .toc-list li + li {{
    border-top: 1px solid rgba(122, 110, 96, 0.18);
  }}
  .toc-list a {{
    display: grid;
    grid-template-columns: 28px auto 1fr;
    gap: 10px;
    align-items: baseline;
    padding: 9px 0;
    text-decoration: none;
    font-family: var(--sans);
    font-size: 13px;
    line-height: 1.5;
    color: var(--body);
    transition: color 0.15s ease;
  }}
  .toc-list a:hover {{ color: var(--accent); }}
  .toc-num {{
    font-family: var(--display);
    font-style: italic;
    font-size: 15px;
    color: var(--accent);
  }}
  .toc-sec {{
    font-size: 11px;
    color: var(--muted);
    white-space: nowrap;
  }}
  .toc-title {{ word-break: keep-all; }}

  /* Editor's note */
  .editors-note {{
    max-width: 640px;
    margin: 44px auto 0;
    padding: 26px 30px;
    border-left: 2px solid var(--accent);
    background: rgba(229, 220, 203, 0.45);
  }}
  .note-kicker {{
    font-family: var(--mono);
    font-size: 10px;
    letter-spacing: 0.24em;
    color: var(--accent);
    margin-bottom: 12px;
  }}
  .note-text {{
    margin: 0;
    font-size: 1.02rem;
    line-height: 1.95;
    color: var(--body);
    word-break: keep-all;
    white-space: pre-line;
  }}

  /* Sections */
  .journal-section {{
    max-width: 680px;
    margin: 56px auto 0;
  }}
  .sec-head {{
    padding: 12px 0 14px;
    border-top: 1px solid var(--ink);
    border-bottom: 2px solid var(--accent);
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 16px;
    flex-wrap: wrap;
  }}
  .sec-en {{
    font-family: var(--mono);
    font-size: 10.5px;
    letter-spacing: 0.22em;
    text-transform: uppercase;
    color: var(--accent);
  }}
  .sec-kr {{
    margin: 0;
    font-family: var(--sans);
    font-size: 0.92rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    color: var(--ink);
  }}

  .entry {{
    display: grid;
    grid-template-columns: 44px 1fr;
    gap: 16px;
    padding: 30px 0;
    border-bottom: 1px solid var(--rule);
    scroll-margin-top: 72px;
  }}
  .entry:last-child {{ border-bottom: 0; padding-bottom: 8px; }}
  .entry-lead {{
    display: block;
    margin-top: 24px;
    padding: clamp(24px, 3.6vw, 34px);
    background: var(--surface);
    border: 1px solid var(--rule);
    border-left: 3px solid var(--accent);
  }}
  .entry-num {{
    font-family: var(--display);
    font-style: italic;
    font-size: 1.65rem;
    line-height: 1.1;
    color: var(--accent);
  }}
  .entry-kicker {{
    font-family: var(--mono);
    font-size: 10.5px;
    letter-spacing: 0.18em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 9px;
  }}
  .entry-lead .entry-kicker {{ color: var(--accent); font-weight: 500; }}
  .entry-title {{
    margin: 0 0 12px;
    font-family: var(--heading);
    font-size: 1.28rem;
    font-weight: 700;
    line-height: 1.44;
    letter-spacing: -0.015em;
    word-break: keep-all;
  }}
  .entry-lead .entry-title {{
    font-size: clamp(1.35rem, 2.5vw, 1.72rem);
    line-height: 1.38;
  }}
  .entry-title a {{
    text-decoration: none;
    transition: color 0.15s ease;
  }}
  .entry-title a:hover {{ color: var(--accent); }}
  .entry-note {{
    margin: 0 0 16px;
    font-size: 0.98rem;
    line-height: 1.88;
    color: var(--body);
    word-break: keep-all;
  }}
  .entry-meta {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    font-family: var(--sans);
    font-size: 12.5px;
    color: var(--muted);
  }}
  .read-link {{
    color: var(--accent);
    font-weight: 600;
    text-decoration: none;
    border-bottom: 1px solid var(--accent-soft);
    padding-bottom: 2px;
    transition: opacity 0.15s ease;
  }}
  .read-link:hover {{ opacity: 0.72; }}

  /* Next week & feedback */
  .feedback-wrap {{
    max-width: 680px;
    margin: 44px auto 0;
    text-align: center;
  }}
  .feedback-link {{
    display: inline-block;
    padding: 13px 24px;
    background: var(--surface);
    border: 1px solid var(--rule);
    font-family: var(--sans);
    font-size: 13px;
    font-weight: 500;
    color: var(--accent);
    text-decoration: none;
  }}
  .next-band {{
    max-width: 680px;
    margin: 48px auto 0;
    padding: 26px 30px;
    text-align: center;
    background: var(--surface);
    border-top: 1px solid var(--rule);
    border-bottom: 1px solid var(--rule);
  }}
  .next-kicker {{
    font-family: var(--mono);
    font-size: 10.5px;
    letter-spacing: 0.22em;
    color: var(--accent);
    margin-bottom: 8px;
  }}
  .next-copy {{
    margin: 0;
    font-size: 1rem;
    line-height: 1.8;
    color: var(--body);
    word-break: keep-all;
  }}

  /* Colophon */
  .colophon {{
    max-width: 680px;
    margin: 68px auto 0;
    padding-top: 32px;
    border-top: 1px solid var(--rule);
    text-align: center;
  }}
  .colophon-brand {{
    font-family: var(--display);
    font-size: 1.7rem;
    font-weight: 600;
    letter-spacing: 0.06em;
    margin-bottom: 6px;
  }}
  .colophon-note {{
    margin: 0 0 22px;
    font-family: var(--sans);
    font-size: 12.5px;
    line-height: 1.85;
    color: var(--muted);
  }}
  .archive-btn {{
    display: inline-block;
    font-family: var(--sans);
    font-size: 12.5px;
    color: var(--ink);
    text-decoration: none;
    padding: 10px 22px;
    border: 1px solid var(--rule);
    background: var(--surface);
    transition: border-color 0.15s ease, color 0.15s ease;
  }}
  .archive-btn:hover {{
    border-color: var(--accent);
    color: var(--accent);
  }}

  @media (max-width: 680px) {{
    .topbar-inner {{ padding: 11px 16px; }}
    .top-issue {{ display: none; }}
    .page {{ padding: 26px 16px 60px; }}
    .toc-box {{ padding: 18px 18px; }}
    .toc-list a {{ grid-template-columns: 24px 1fr; gap: 4px 8px; }}
    .toc-sec {{ display: none; }}
    .entry {{ grid-template-columns: 32px 1fr; gap: 10px; padding: 24px 0; }}
    .entry-lead {{ padding: 20px 18px; }}
    .editors-note {{ padding: 20px; }}
  }}
</style>
</head>
<body>
  <nav class="topbar" aria-label="매거진 상단 이동">
    <div class="topbar-inner">
      <a class="back-link" href="../index.html">&larr; 가판대</a>
      <a class="top-brand" href="../index.html">{MASTHEAD}</a>
      <span class="top-issue">VOL. {issue_no:02d} &middot; {date_kr}</span>
    </div>
  </nav>

  <main class="page">
    <header class="cover-header">
      <div class="cover-meta">
        <span class="meta-vol">VOL. {issue_no:02d}</span>
        {season_pill}
        <span>&middot;</span>
        <span>{date_kr} ({wd_kr})</span>
        <span>&middot;</span>
        <span>SEOUL</span>
      </div>
      <div class="wordmark">{MASTHEAD}</div>
      <p class="subtitle">{esc(subtitle)}</p>
      <div class="ornament" aria-hidden="true">&#10022;</div>
{plate_html}
      <h1 class="cover-title">{hero_title_html}</h1>
      {stand_html}
    </header>

    <section class="toc-box" aria-label="이번 호 차례">
      <div class="toc-label">INDEX &middot; 이번 호 차례</div>
      <ol class="toc-list">
{chr(10).join(toc_rows)}
      </ol>
    </section>
{opening_html}
{chr(10).join(sec_blocks)}
{feedback_html}
{next_html}

    <footer class="colophon">
      <div class="colophon-brand">{MASTHEAD}</div>
      <p class="colophon-note">
        {esc(subtitle)} &middot; {ARRIVAL_LINE}<br>
        {DESK_LABEL} &middot; VOL. {issue_no:02d} &middot; SEOUL
      </p>
      <a class="archive-btn" href="../index.html">&larr; 지난 호 가판대로</a>
    </footer>
  </main>
</body>
</html>"""
