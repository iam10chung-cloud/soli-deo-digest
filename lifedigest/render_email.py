"""HTML email & responsive web magazine rendering for Soli Deo.

Matches the approved contemplative Catholic monograph art direction:
  paper   #F0E9DC    desk    #E3DAC9    surface #E5DCCB    mat #E9E1D2
  ink     #231B15    body    #41362D    muted   #7A6E60    rule #D3C8B4
  default accent  #5C3649  (Deep Plum — Advent / Lent)

Optional `season:` line in `cover.txt` overrides the accent:
  - 대림 / 사순             -> #5C3649 (Deep Plum)
  - 연중                    -> #465643 (Monastic Olive)
  - 성탄 / 부활             -> #8E6B36 (Antique Gold)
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

DESK = "#E3DAC9"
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

# Avoid legacy Windows bitmap 'Batang' so browser/mail rendering stays smooth.
DISPLAY_EMAIL = "'Cormorant Garamond', Georgia, 'Times New Roman', serif"
SERIF_EMAIL = "'Gowun Batang', 'Noto Serif KR', 'NanumMyeongjo', 'AppleMyungjo', 'Apple SD Gothic Neo', 'Malgun Gothic', Georgia, serif"
SANS_EMAIL = "'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', Arial, sans-serif"
MONO_EMAIL = "'IBM Plex Mono', 'SFMono-Regular', Consolas, 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', monospace"

_WEEKDAYS_EN = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
_WEEKDAYS_KR = ("월", "화", "수", "목", "금", "토", "일")
_ROMAN = ("I", "II", "III", "IV")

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


def _latin_label(season: str = "") -> str:
    key = (season or "").strip().lower()
    if any(k in key for k in ("장미", "가우데테", "gaudete")):
        return "GAUDETE"
    if any(k in key for k in ("대림", "advent")):
        return "TEMPUS ADVENTUS"
    if any(k in key for k in ("사순", "lent")):
        return "QUADRAGESIMA"
    if any(k in key for k in ("연중", "ordinary")):
        return "TEMPUS PER ANNUM"
    if any(k in key for k in ("성탄", "christmas")):
        return "NATIVITAS DOMINI"
    if any(k in key for k in ("부활", "easter")):
        return "TEMPUS PASCHALE"
    return "SOLI DEO GLORIA"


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
    return (a.source_name or "").startswith("컨셉")


def split_sections(
    articles: list[Article],
    lead_locked: bool = False,
) -> dict[str, list[Article]]:
    """기사를 3개 섹션에 나눠 담는다 (기본 각 2건, 컨셉 영성 기사는 최대 4건).

    `lead_locked=True` 이면 0번 기사를 `theme`(이주의 메인 테마) 01번에 고정한다.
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
        <td align="center" style="padding:36px 0 14px 0;border-bottom:1px solid {INK};">
          <div style="font-family:{MONO_EMAIL};font-size:10px;line-height:15px;
               letter-spacing:0.22em;text-transform:uppercase;color:{accent};">
            {roman} &nbsp;&middot;&nbsp; {head_en}
          </div>
          <div style="font-family:{SERIF_EMAIL};font-size:16px;line-height:1.45;
               font-weight:700;letter-spacing:0.04em;color:{INK};padding-top:4px;">
            {head_kr}
          </div>
        </td>
      </tr>"""


def _email_theme_row(a: Article, index: int, title: str, accent: str, last_in_sec: bool) -> str:
    border = "" if last_in_sec else f"border-bottom:1px solid {RULE};"
    note = (a.digest_note or "").strip()
    note_html = ""
    if note:
        note_html = (
            f'<div style="font-family:{SERIF_EMAIL};font-size:14.5px;line-height:1.82;'
            f'color:{BODY};padding-bottom:12px;word-break:keep-all;">{esc(note)}</div>'
        )
    source = esc(_format_source(a))
    tlabel = esc(topic_label(a.topic))
    return f"""
      <tr>
        <td align="center" style="padding:26px 14px;{border}">
          <div style="font-family:{DISPLAY_EMAIL};font-style:italic;font-size:21px;
               line-height:1;color:{accent};">{index:02d}</div>
          <div style="font-family:{SANS_EMAIL};font-size:11px;color:{MUTED};
               letter-spacing:0.05em;padding:6px 0 10px 0;">{tlabel}</div>
          <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer"
             style="text-decoration:none;color:{INK};">
            <div class="h-lead" style="font-family:{SERIF_EMAIL};font-size:21px;line-height:1.4;
                 font-weight:700;color:{INK};padding-bottom:12px;word-break:keep-all;">
              {esc(title)}
            </div>
          </a>
          {note_html}
          <div style="font-family:{SANS_EMAIL};font-size:11.5px;color:{MUTED};">
            {source} &nbsp;
            <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer"
               style="color:{accent};font-weight:600;text-decoration:none;
               border-bottom:1px solid {accent};padding-bottom:1px;">원문 읽기 &#8599;</a>
          </div>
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
    bot_pad = "10px" if last_in_sec else "22px"
    note = (a.digest_note or "").strip()
    note_html = ""
    if note:
        note_html = (
            f'<div style="font-family:{SERIF_EMAIL};font-size:14px;line-height:1.8;'
            f'color:{BODY};padding-bottom:10px;word-break:keep-all;">{esc(note)}</div>'
        )
    source = esc(_format_source(a))
    tlabel = esc(topic_label(a.topic))
    return f"""
      <tr>
        <td style="padding:22px 0 {bot_pad} 0;{border}">
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td width="40" valign="top" style="padding:2px 0 0 0;
                  font-family:{DISPLAY_EMAIL};font-size:20px;
                  line-height:22px;font-style:italic;color:{accent};">
                {index:02d}
              </td>
              <td valign="top">
                <div style="font-family:{SANS_EMAIL};font-size:11px;line-height:16px;
                     color:{MUTED};letter-spacing:0.04em;padding-bottom:6px;">
                  {tlabel}
                </div>
                <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer"
                   style="text-decoration:none;color:{INK};">
                  <div class="h-item" style="font-family:{SERIF_EMAIL};font-size:18.5px;line-height:1.42;
                       font-weight:700;color:{INK};padding-bottom:8px;word-break:keep-all;">
                    {esc(title)}
                  </div>
                </a>
                {note_html}
                <div style="font-family:{SANS_EMAIL};font-size:11.5px;line-height:18px;color:{MUTED};">
                  {source} &nbsp;
                  <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer"
                     style="color:{accent};font-weight:500;text-decoration:none;
                     border-bottom:1px solid {accent_soft};padding-bottom:1px;">원문 읽기 &#8599;</a>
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
            if key == "theme":
                section_html += _email_theme_row(a, g, title, accent, last_in_sec)
            else:
                section_html += _email_article_row(a, g, last_in_sec, title, accent, accent_soft)

    clean_title = clean_cover_line(issue.cover_line)
    banner_text = (issue.standfirst or issue.theme or "").strip()
    preheader = f"{clean_title} — {banner_text}"[:150] if banner_text else clean_title[:150]

    top_web_link = ""
    if web_url:
        top_web_link = (
            f'<a href="{esc(web_url)}" target="_blank" rel="noopener noreferrer" '
            f'style="font-family:{SANS_EMAIL};font-size:11px;color:{MUTED};'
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
        cover_html = f"""
        <tr>
          <td style="padding:20px 0 0 0;">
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
          <td align="center" style="padding:28px 0 16px 0;">
            <div style="font-size:12px;color:{accent};padding-bottom:8px;">&#10016;</div>
            <div style="font-family:{DISPLAY_EMAIL};font-size:44px;line-height:0.98;
                 font-weight:600;letter-spacing:0.14em;text-transform:uppercase;color:{INK};">{MASTHEAD}</div>
            <div style="font-family:{SERIF_EMAIL};font-size:13px;letter-spacing:0.2em;
                 color:{MUTED};padding-top:8px;">{esc(subtitle)}</div>
          </td>
        </tr>"""

    fallback_headline = ""
    if not cover and clean_title:
        fallback_headline = (
            f'<div style="font-family:{SERIF_EMAIL};font-size:25px;line-height:1.34;font-weight:700;'
            f'color:{INK};padding:6px 0 12px 0;word-break:keep-all;">'
            f'{_cover_lines_html(issue.cover_line)}</div>'
        )

    banner_html = ""
    if banner_text or fallback_headline:
        bt_inner = ""
        if banner_text:
            bt_inner = (
                f'<div style="font-family:{SERIF_EMAIL};font-size:15px;line-height:1.84;'
                f'color:{MUTED};word-break:keep-all;">{esc(banner_text)}</div>'
            )
        banner_html = f"""
        <tr>
          <td align="center" class="pad-card" style="padding:24px 20px 10px 20px;">
            {fallback_headline}
            {bt_inner}
          </td>
        </tr>"""

    opening_text = (getattr(issue, "opening", "") or "").strip()
    opening_html = ""
    if opening_text:
        opening_html = f"""
        <tr>
          <td style="padding:22px 0 4px 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="border-top:1px solid {RULE};border-bottom:1px solid {RULE};background:#F4EFE4;">
              <tr>
                <td class="pad-card" style="padding:22px 24px;">
                  <div align="center" style="font-family:{MONO_EMAIL};font-size:10px;line-height:15px;
                       letter-spacing:0.22em;text-transform:uppercase;color:{accent};
                       padding-bottom:12px;">EDITOR&#8217;S NOTE &nbsp;&middot;&nbsp; 여는 글</div>
                  <div style="font-family:{SERIF_EMAIL};font-size:15px;line-height:1.9;
                       color:{INK};word-break:keep-all;">{esc(opening_text)}</div>
                </td>
              </tr>
            </table>
          </td>
        </tr>"""

    footer_extras = ""
    if FEEDBACK_URL:
        footer_extras += f"""
        <tr>
          <td style="padding:34px 0 0 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="background:{SURFACE};border:1px solid {RULE};">
              <tr>
                <td align="center" style="padding:15px 14px;">
                  <a href="{esc(FEEDBACK_URL)}" target="_blank" rel="noopener noreferrer"
                     style="font-family:{SANS_EMAIL};font-size:12px;color:{accent};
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
                   style="background:{SURFACE};border-top:2px solid {accent};">
              <tr>
                <td align="center" class="pad-card" style="padding:20px 24px;">
                  <div style="font-family:{MONO_EMAIL};font-size:10px;letter-spacing:0.22em;
                       text-transform:uppercase;color:{accent};padding-bottom:6px;">
                    NEXT WEEK &nbsp;&middot;&nbsp; 다음 주 예고
                  </div>
                  <div style="font-family:{SERIF_EMAIL};font-size:14.5px;line-height:1.75;
                       color:{INK};word-break:keep-all;">{esc(next_week_clean)}</div>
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
            f'style="font-family:{SANS_EMAIL};font-size:11.5px;color:{accent};font-weight:600;'
            f'text-decoration:none;border-bottom:1px solid {accent};padding-bottom:1px;">'
            f'웹 매거진으로 읽기 &#8599;</a>'
            f' &nbsp;&middot;&nbsp; '
            f'<a href="{SITE_HOME}" target="_blank" rel="noopener noreferrer" '
            f'style="font-family:{SANS_EMAIL};font-size:11.5px;color:{MUTED};text-decoration:none;">'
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
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500&family=Gowun+Batang:wght@400;700&family=IBM+Plex+Mono:wght@400;500&family=Noto+Sans+KR:wght@400;500;600&family=Noto+Serif+KR:wght@400;600;700&display=swap" rel="stylesheet">
<style>
  body {{ -webkit-font-smoothing: antialiased; }}
  a:focus:not(:focus-visible) {{ outline: none; }}
  @media only screen and (max-width: 620px) {{
    .outer-pad {{ padding: 14px 10px 28px 10px !important; }}
    .sheet-pad {{ padding: 20px 18px 28px 18px !important; }}
    .pad-card {{ padding: 18px 14px !important; }}
    .mat-pad {{ padding: 7px !important; }}
    .h-lead {{ font-size: 19px !important; line-height: 1.4 !important; }}
    .h-item {{ font-size: 17px !important; line-height: 1.42 !important; }}
  }}
</style>
</head>
<body style="margin:0;padding:0;background:{DESK};color:{INK};-webkit-text-size-adjust:100%;">
<div style="display:none;font-size:1px;color:{DESK};line-height:1px;max-height:0;
     max-width:0;opacity:0;overflow:hidden;">{esc(preheader)}</div>

<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
       style="background:{DESK};margin:0;padding:0;">
  <tr>
    <td align="center" class="outer-pad" style="padding:26px 14px 44px 14px;">

      <table role="presentation" cellpadding="0" cellspacing="0" border="0"
             width="648" style="width:100%;max-width:648px;background:{PAPER};border:1px solid {RULE};">
        <tr>
          <td class="sheet-pad" style="padding:26px 26px 38px 26px;">

            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <!-- utility bar -->
              <tr>
                <td style="padding:0 0 10px 0;">
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                    <tr>
                      <td style="font-family:{SERIF_EMAIL};font-size:11.5px;letter-spacing:0.1em;
                          color:{MUTED};">
                        &#10016; &nbsp;{esc(subtitle)}
                      </td>
                      <td align="right">{top_web_link}</td>
                    </tr>
                  </table>
                </td>
              </tr>

              <!-- issue strip -->
              <tr>
                <td style="padding:10px 0;border-top:1px solid {INK};border-bottom:1px solid {RULE};">
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                    <tr>
                      <td style="font-family:{MONO_EMAIL};font-size:10.5px;letter-spacing:0.18em;
                          text-transform:uppercase;color:{accent};font-weight:bold;">
                        VOL. {issue_no:02d}{season_cell}
                      </td>
                      <td align="right" style="font-family:{MONO_EMAIL};font-size:10.5px;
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
                      <td align="center" style="padding:22px 0 0 0;font-family:{SANS_EMAIL};font-size:11.5px;
                          line-height:1.85;color:{MUTED};">
                        <div style="font-size:13px;color:{accent};padding-bottom:3px;">&#10016;</div>
                        <div style="font-family:{DISPLAY_EMAIL};font-size:17px;font-weight:600;
                             color:{INK};letter-spacing:0.12em;text-transform:uppercase;padding-bottom:2px;">
                          {MASTHEAD}
                        </div>
                        {ARRIVAL_LINE} &nbsp;&middot;&nbsp; {DESK_LABEL}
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
    """Return the full responsive Soli Deo monograph issue sheet (docs/issues/)."""
    del web_url
    accent, accent_soft, season_badge = resolve_season(season)
    latin = _latin_label(season)
    date_kr = f"{issue_date.year}. {issue_date.month:02d}. {issue_date.day:02d}"
    wd_kr = _WEEKDAYS_KR[issue_date.weekday()]
    web_titles = issue.titles_for("web") if hasattr(issue, "titles_for") else []

    secs = split_sections(articles, lead_locked=lead_locked)
    pos = {id(a): i for i, a in enumerate(articles)}
    ordered_titles: list[str] = []
    sec_blocks: list[str] = []

    g = 0
    sec_num = 0
    for key, head_kr, head_en in SECTIONS:
        bucket = secs.get(key) or []
        if not bucket:
            continue
        roman = _ROMAN[sec_num] if sec_num < len(_ROMAN) else str(sec_num + 1)
        sec_num += 1
        entries: list[tuple[int, Article, str]] = []
        for a in bucket:
            g += 1
            p = pos[id(a)]
            t = (
                (web_titles[p] if p < len(web_titles) and web_titles[p] else None)
                or a.korean_title
                or a.title
            )
            ordered_titles.append(t)
            entries.append((g, a, t))

        if key == "theme":
            inner = "\n".join(
                f"""        <article class="sd-feature-entry" id="reading-{idx:02d}">
          <div class="sd-num-serif">{idx:02d}</div>
          <div class="sd-topic">{esc(topic_label(a.topic))}</div>
          <h3><a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">{esc(t)}</a></h3>
          {f'<p class="sd-entry-note">{esc(a.digest_note.strip())}</p>' if (a.digest_note or '').strip() else ''}
          <div class="sd-entry-foot">
            {esc(_format_source(a))}
            <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">원문 읽기 &#8599;</a>
          </div>
        </article>"""
                for idx, a, t in entries
            )
        elif key == "society":
            cols = "\n".join(
                f"""          <article class="sd-spread-col{' span-full' if len(entries) % 2 == 1 and bi == len(entries) - 1 else ''}" id="reading-{idx:02d}">
            <div>
              <div class="sd-num-serif">{idx:02d}</div>
              <div class="sd-topic">{esc(topic_label(a.topic))}</div>
              <h3><a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">{esc(t)}</a></h3>
              {f'<p class="sd-entry-note">{esc(a.digest_note.strip())}</p>' if (a.digest_note or '').strip() else ''}
            </div>
            <div class="sd-entry-foot">
              {esc(_format_source(a))}
              <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">원문 읽기 &#8599;</a>
            </div>
          </article>"""
                for bi, (idx, a, t) in enumerate(entries)
            )
            inner = f'        <div class="sd-spread-grid">\n{cols}\n        </div>'
        else:
            inner = "\n".join(
                f"""        <article class="sd-list-row" id="reading-{idx:02d}">
          <div class="sd-num-serif">{idx:02d}</div>
          <div>
            <div class="sd-topic">{esc(topic_label(a.topic))}</div>
            <h3><a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">{esc(t)}</a></h3>
            {f'<p class="sd-entry-note">{esc(a.digest_note.strip())}</p>' if (a.digest_note or '').strip() else ''}
            <div class="sd-entry-foot">
              {esc(_format_source(a))}
              <a href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">원문 읽기 &#8599;</a>
            </div>
          </div>
        </article>"""
                for idx, a, t in entries
            )

        sec_blocks.append(f"""      <section class="sd-chapter" aria-label="{head_kr}">
        <header class="sd-chapter-head">
          <div class="sd-chapter-en">{roman} &middot; {head_en}</div>
          <h2 class="sd-chapter-kr">{head_kr}</h2>
        </header>
{inner}
      </section>""")

    clean_title = clean_cover_line(issue.cover_line) or f"Soli Deo Vol. {issue_no:02d}"
    hero_title_html = _cover_lines_html(issue.cover_line or clean_title)
    standfirst = (issue.standfirst or issue.theme or "").strip()
    cover_src, is_clean_cover = _pick_web_cover(images, file_paths)
    toc_meta = " || ".join(ordered_titles[:3])
    folio_center = f"VOL. {issue_no:02d} &middot; {esc(season_badge)}" if season_badge else f"VOL. {issue_no:02d}"
    plate_foot = f"{esc(season_badge)} &middot; {date_kr} ({wd_kr})" if season_badge else f"{date_kr} ({wd_kr})"

    if cover_src and is_clean_cover:
        hero_html = f"""
      <div class="sd-hero-wrap">
        <div class="sd-plate-frame">
          <figure class="sd-cover-plate">
            <img src="{esc(cover_src)}" alt="Soli Deo Vol. {issue_no:02d} 표지 사진" loading="eager">
            <div class="cover-scrim-sd" aria-hidden="true"></div>
            <figcaption class="sd-cover-overlay">
              <div>
                <div class="sd-cover-top-title">Soli Deo</div>
                <div class="sd-cover-top-sub">{esc(latin)} &middot; VOL. {issue_no:02d}</div>
              </div>
              <div>
                <div class="sd-cover-rule" aria-hidden="true"></div>
                <h1 class="sd-cover-headline">{hero_title_html}</h1>
                <div class="sd-cover-liturgy">{plate_foot}</div>
              </div>
            </figcaption>
          </figure>
        </div>
      </div>"""
    elif cover_src:
        hero_html = f"""
      <div class="sd-hero-wrap">
        <div class="sd-plate-frame">
          <img class="sd-stamped-img" src="{esc(cover_src)}" alt="{esc(clean_title)}" loading="eager">
          <h1 class="sr-only">{esc(clean_title)}</h1>
        </div>
      </div>"""
    else:
        hero_html = f"""
      <div class="sd-hero-typo">
        <div class="sd-cover-top-title sd-dark">Soli Deo</div>
        <div class="sd-cover-top-sub sd-muted">{esc(subtitle)} &middot; VOL. {issue_no:02d}</div>
        <div class="sd-ornament" aria-hidden="true">&#10016;</div>
        <h1 class="sd-cover-headline sd-dark">{hero_title_html}</h1>
      </div>"""

    stand_html = f'<p class="sd-standfirst-center">{esc(standfirst)}</p>' if standfirst else ""

    opening_text = (getattr(issue, "opening", "") or "").strip()
    opening_html = ""
    if opening_text:
        opening_html = f"""
      <section class="sd-editor-note" aria-label="여는 글">
        <div class="sd-editor-label">EDITOR&#8217;S NOTE &middot; 여는 글</div>
        <p class="sd-editor-copy">{esc(opening_text)}</p>
      </section>"""

    feedback_html = ""
    if FEEDBACK_URL:
        feedback_html = f"""
      <div class="sd-feedback">
        <a href="{esc(FEEDBACK_URL)}" target="_blank" rel="noopener noreferrer">
          이번 주 뉴스레터는 어떠셨나요 &mdash; 편집장에게 한마디 &rarr;
        </a>
      </div>"""

    next_week_clean = (next_week or "").strip()
    next_html = ""
    if next_week_clean:
        next_html = f"""
      <aside class="sd-next" aria-label="다음 주 예고">
        <div class="sd-next-label">NEXT WEEK &middot; 다음 주 예고</div>
        <p class="sd-next-copy">{esc(next_week_clean)}</p>
      </aside>"""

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
<meta name="mag-clean" content="{'1' if is_clean_cover else '0'}">
<meta name="mag-season" content="{esc(season_badge)}">
<meta name="mag-latin" content="{esc(latin)}">
<meta name="mag-accent" content="{accent}">
<meta name="mag-count" content="{g}">
<meta name="mag-toc" content="{esc(toc_meta)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500&family=Gowun+Batang:wght@400;700&family=IBM+Plex+Mono:wght@400;500&family=Noto+Sans+KR:wght@400;500;600&family=Noto+Serif+KR:wght@400;600;700&display=swap" rel="stylesheet">
<style>
  @font-face {{
    font-family: 'NanumMyeongjoLocal';
    src: url('../fonts/NanumMyeongjo-Regular.woff2') format('woff2');
    font-weight: 400; font-style: normal; font-display: swap;
  }}
  @font-face {{
    font-family: 'NanumMyeongjoLocal';
    src: url('../fonts/NanumMyeongjo-Bold.woff2') format('woff2');
    font-weight: 700; font-style: normal; font-display: swap;
  }}
  :root {{
    --desk: {DESK};
    --paper: {PAPER};
    --surface: {SURFACE};
    --mat: {MAT};
    --ink: {INK};
    --body: {BODY};
    --muted: {MUTED};
    --rule: {RULE};
    --accent: {accent};
    --accent-soft: {accent_soft};
    --font-display: 'Cormorant Garamond', 'Noto Serif KR', 'NanumMyeongjoLocal', Georgia, serif;
    --font-lit: 'Gowun Batang', 'Noto Serif KR', 'NanumMyeongjoLocal', 'AppleMyungjo', Georgia, serif;
    --font-sans: 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif;
    --font-mono: 'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', monospace;
  }}
  *, *::before, *::after {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; background: var(--desk); }}
  body {{
    margin: 0;
    padding: 28px 18px 56px;
    background: var(--desk);
    color: var(--ink);
    font-family: var(--font-lit);
    -webkit-font-smoothing: antialiased;
    text-rendering: optimizeLegibility;
  }}
  a {{ color: inherit; }}
  a:focus:not(:focus-visible) {{ outline: none; }}
  .sr-only {{
    position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
    overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0;
  }}

  .sheet {{
    max-width: 880px;
    margin: 0 auto;
    background: var(--paper);
    border: 1px solid var(--rule);
    box-shadow: 0 18px 48px rgba(35, 27, 21, 0.08);
  }}
  .sd-in {{
    padding: 32px 54px 56px;
  }}

  /* Single slim folio */
  .sd-folio {{
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    gap: 10px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--rule);
    font-family: var(--font-mono);
    font-size: 10.5px;
    letter-spacing: 0.16em;
    text-transform: uppercase;
    color: var(--muted);
  }}
  .sd-back {{
    justify-self: start;
    font-family: var(--font-sans);
    font-size: 12px;
    letter-spacing: 0;
    color: var(--ink);
    text-decoration: none;
    transition: color 0.15s ease;
  }}
  .sd-back:hover {{ color: var(--accent); }}
  .sd-folio-center {{
    text-align: center;
    color: var(--accent);
    font-weight: 500;
  }}
  .sd-folio-right {{ text-align: right; }}

  /* Matted gallery cover plate — fits cleanly inside a laptop viewport */
  .sd-hero-wrap {{ margin-top: 24px; }}
  .sd-plate-frame {{
    padding: 12px;
    background: var(--mat);
    border: 1px solid var(--rule);
  }}
  .sd-cover-plate {{
    position: relative;
    margin: 0;
    aspect-ratio: 16 / 9.8;
    max-height: 70vh;
    min-height: 340px;
    overflow: hidden;
    background: #1E1915;
  }}
  .sd-cover-plate img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: 56% 52%;
    display: block;
  }}
  .sd-stamped-img {{ width: 100%; height: auto; display: block; }}
  .cover-scrim-sd {{
    position: absolute;
    inset: 0;
    background: linear-gradient(
      180deg,
      rgba(22, 16, 12, 0.56) 0%,
      rgba(22, 16, 12, 0.08) 36%,
      rgba(22, 16, 12, 0.14) 52%,
      rgba(18, 13, 10, 0.90) 100%
    );
  }}
  .sd-cover-overlay {{
    position: absolute;
    inset: 0;
    padding: clamp(22px, 3.8vw, 34px) clamp(20px, 4vw, 36px);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    align-items: center;
    text-align: center;
    color: #F7F2E8;
  }}
  .sd-cover-top-title {{
    font-family: var(--font-display);
    font-size: clamp(28px, 4.4vw, 44px);
    font-weight: 500;
    letter-spacing: 0.24em;
    text-transform: uppercase;
    text-shadow: 0 1px 12px rgba(0, 0, 0, 0.35);
  }}
  .sd-cover-top-sub {{
    font-family: var(--font-mono);
    font-size: 9.5px;
    letter-spacing: 0.24em;
    text-transform: uppercase;
    color: rgba(247, 242, 232, 0.78);
    margin-top: 6px;
  }}
  .sd-cover-rule {{
    width: 34px;
    height: 1px;
    background: rgba(247, 242, 232, 0.58);
    margin: 0 auto 12px;
  }}
  .sd-cover-headline {{
    margin: 0;
    font-family: var(--font-lit);
    font-size: clamp(22px, 3vw, 33px);
    font-weight: 700;
    line-height: 1.38;
    letter-spacing: 0.01em;
    max-width: 17em;
    word-break: keep-all;
    overflow-wrap: break-word;
    text-wrap: balance;
    text-shadow: 0 2px 14px rgba(0, 0, 0, 0.48);
  }}
  .sd-cover-liturgy {{
    margin-top: 9px;
    font-family: var(--font-sans);
    font-size: 12px;
    letter-spacing: 0.08em;
    color: rgba(247, 242, 232, 0.82);
  }}
  .sd-hero-typo {{
    margin-top: 24px;
    padding: 44px 28px;
    text-align: center;
    background: var(--mat);
    border: 1px solid var(--rule);
  }}
  .sd-dark {{ color: var(--ink); text-shadow: none; }}
  .sd-muted {{ color: var(--muted); }}
  .sd-ornament {{
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 14px;
    color: var(--accent);
    font-size: 13px;
    margin: 16px 0;
  }}
  .sd-ornament::before, .sd-ornament::after {{
    content: "";
    height: 1px;
    width: 68px;
    background: var(--rule);
  }}

  /* Standfirst & Editor's Note */
  .sd-standfirst-center {{
    text-align: center;
    max-width: 34em;
    margin: 26px auto 0;
    font-size: 16px;
    line-height: 1.86;
    color: var(--muted);
    word-break: keep-all;
  }}
  .sd-editor-note {{
    max-width: 580px;
    margin: 28px auto 0;
    padding: 24px 28px;
    border-top: 1px solid var(--rule);
    border-bottom: 1px solid var(--rule);
    background: rgba(255, 255, 255, 0.24);
  }}
  .sd-editor-label {{
    text-align: center;
    font-family: var(--font-mono);
    font-size: 10px;
    letter-spacing: 0.22em;
    text-transform: uppercase;
    color: var(--accent);
    margin-bottom: 14px;
  }}
  .sd-editor-copy {{
    margin: 0;
    font-size: 16px;
    line-height: 1.92;
    color: var(--ink);
    word-break: keep-all;
    white-space: pre-line;
  }}
  .sd-editor-copy::first-letter {{
    float: left;
    font-size: 46px;
    line-height: 0.9;
    padding: 5px 10px 0 0;
    font-weight: 700;
    color: var(--accent);
  }}

  /* Chapters — distinct pacing for I / II / III */
  .sd-chapter {{ margin-top: 46px; }}
  .sd-chapter-head {{
    text-align: center;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--ink);
  }}
  .sd-chapter-en {{
    font-family: var(--font-mono);
    font-size: 10px;
    letter-spacing: 0.22em;
    text-transform: uppercase;
    color: var(--accent);
  }}
  .sd-chapter-kr {{
    margin: 6px 0 0;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 0.04em;
    color: var(--ink);
  }}
  .sd-feature-entry {{
    padding: 32px 0;
    border-bottom: 1px solid var(--rule);
    max-width: 660px;
    margin: 0 auto;
    text-align: center;
  }}
  .sd-num-serif {{
    font-family: var(--font-display);
    font-style: italic;
    font-size: 22px;
    color: var(--accent);
    line-height: 1;
  }}
  .sd-topic {{
    font-family: var(--font-sans);
    font-size: 11px;
    color: var(--muted);
    letter-spacing: 0.05em;
    margin-top: 6px;
  }}
  .sd-feature-entry h3 {{
    margin: 12px 0 14px;
    font-size: clamp(21px, 2.7vw, 26px);
    font-weight: 700;
    line-height: 1.42;
    word-break: keep-all;
  }}
  .sd-entry-note {{
    margin: 0 auto 14px;
    font-size: 15px;
    line-height: 1.84;
    color: var(--body);
    word-break: keep-all;
    max-width: 34em;
  }}
  .sd-entry-foot {{
    font-family: var(--font-sans);
    font-size: 11.5px;
    color: var(--muted);
  }}
  .sd-entry-foot a {{
    color: var(--accent);
    text-decoration: none;
    border-bottom: 1px solid var(--accent-soft);
    margin-left: 8px;
    font-weight: 500;
  }}
  .sd-entry-foot a:hover {{ opacity: 0.72; }}

  .sd-spread-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
  }}
  .sd-spread-col {{
    padding: 28px 26px 28px 0;
    border-bottom: 1px solid var(--rule);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .sd-spread-col:nth-child(even) {{
    padding: 28px 0 28px 26px;
    border-left: 1px solid var(--rule);
  }}
  .sd-spread-col.span-full {{
    grid-column: 1 / -1;
    padding: 28px 0;
    border-left: 0;
  }}
  .sd-spread-col h3, .sd-list-row h3 {{
    margin: 8px 0 11px;
    font-size: 19.5px;
    font-weight: 700;
    line-height: 1.44;
    word-break: keep-all;
  }}
  .sd-feature-entry h3 a, .sd-spread-col h3 a, .sd-list-row h3 a {{
    text-decoration: none;
    transition: color 0.15s ease;
  }}
  .sd-feature-entry h3 a:hover, .sd-spread-col h3 a:hover, .sd-list-row h3 a:hover {{
    color: var(--accent);
  }}
  .sd-spread-col .sd-entry-note {{ margin: 0 0 14px; }}

  .sd-list-row {{
    display: grid;
    grid-template-columns: 48px 1fr;
    gap: 16px;
    padding: 26px 0;
    border-bottom: 1px solid var(--rule);
    align-items: start;
  }}
  .sd-list-row .sd-entry-note {{ margin: 0 0 12px; max-width: 38em; }}

  .sd-feedback {{
    margin-top: 38px;
    text-align: center;
  }}
  .sd-feedback a {{
    display: inline-block;
    padding: 12px 24px;
    background: var(--surface);
    border: 1px solid var(--rule);
    font-family: var(--font-sans);
    font-size: 12.5px;
    font-weight: 500;
    color: var(--accent);
    text-decoration: none;
  }}
  .sd-next {{
    margin: 40px auto 0;
    max-width: 600px;
    padding: 22px 26px;
    background: var(--surface);
    border-top: 2px solid var(--accent);
    text-align: center;
  }}
  .sd-next-label {{
    font-family: var(--font-mono);
    font-size: 10px;
    letter-spacing: 0.22em;
    color: var(--accent);
    margin-bottom: 8px;
  }}
  .sd-next-copy {{
    margin: 0;
    font-size: 15px;
    line-height: 1.8;
    color: var(--ink);
    word-break: keep-all;
  }}

  .sd-colophon {{
    margin-top: 46px;
    padding-top: 24px;
    border-top: 1px solid var(--rule);
    text-align: center;
    font-family: var(--font-sans);
    font-size: 12px;
    line-height: 1.9;
    color: var(--muted);
  }}
  .sd-colophon .mark {{ color: var(--accent); font-size: 14px; margin-bottom: 4px; }}
  .sd-colophon strong {{
    font-family: var(--font-display);
    font-size: 18px;
    letter-spacing: 0.12em;
    color: var(--ink);
    text-transform: uppercase;
  }}
  .sd-archive-btn {{
    display: inline-block;
    margin-top: 14px;
    padding: 8px 20px;
    border: 1px solid var(--rule);
    background: var(--surface);
    color: var(--ink);
    font-size: 12px;
    text-decoration: none;
    transition: border-color 0.15s ease, color 0.15s ease;
  }}
  .sd-archive-btn:hover {{ border-color: var(--accent); color: var(--accent); }}

  @media (max-width: 720px) {{
    body {{ padding: 0; background: var(--paper); }}
    .sheet {{ border: 0; box-shadow: none; }}
    .sd-in {{ padding: 18px 18px 42px; }}
    .sd-plate-frame {{ padding: 8px; }}
    .sd-cover-plate {{ aspect-ratio: 4 / 3; max-height: none; min-height: 260px; }}
    .sd-spread-grid {{ grid-template-columns: 1fr; }}
    .sd-spread-col, .sd-spread-col:nth-child(even) {{
      padding: 22px 0;
      border-left: 0;
    }}
    .sd-list-row {{ grid-template-columns: 34px 1fr; gap: 10px; }}
  }}
</style>
</head>
<body>
  <article class="sheet">
    <div class="sd-in">
      <nav class="sd-folio" aria-label="매거진 상단 이동">
        <a class="sd-back" href="../index.html">&larr; 가판대</a>
        <span class="sd-folio-center">{folio_center}</span>
        <span class="sd-folio-right">{date_kr}</span>
      </nav>
{hero_html}
      {stand_html}
{opening_html}
{''.join(sec_blocks)}
{feedback_html}
{next_html}

      <footer class="sd-colophon">
        <div class="mark" aria-hidden="true">&#10016;</div>
        <strong>{MASTHEAD}</strong><br>
        {esc(subtitle)} &middot; {ARRIVAL_LINE}<br>
        {DESK_LABEL} &middot; VOL. {issue_no:02d}<br>
        <a class="sd-archive-btn" href="../index.html">&larr; 가판대로 돌아가기</a>
      </footer>
    </div>
  </article>
</body>
</html>"""
