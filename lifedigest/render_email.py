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
  sits on a soft gradient band that fakes the depth. This is an honest
  compromise, not a bug — do not "fix" it by adding blend modes.
- **No web fonts.** Ultra and Space Mono will not load in Gmail or Outlook. The
  masthead falls back to Georgia/serif, which is a different design but a
  readable one. If you need the exact typeface, the answer is an image header,
  not a font-face.
- Width is **600px** fixed. That is still the only width that renders the same
  everywhere.
- Dark mode: every colour is set explicitly on every element. Clients that
  auto-invert will still invert, but at least we don't rely on inherited colour.

The palette matches the LIFE & posters: paper #EFE8DC, ink #241C14, accent #A87F52.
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

LIFESTYLE_TOPICS = {"sleep", "food", "move", "mind", "skin"}


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def _section_label(topic: str) -> str:
    return "LIFESTYLE" if topic in LIFESTYLE_TOPICS else "LEISURE &amp; TRAVEL"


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
                  {_section_label(a.topic)} &nbsp;·&nbsp; {esc(topic_label(a.topic))}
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


def render_email(articles: list[Article], issue: ComposedIssue,
                 issue_no: int, issue_date: datetime,
                 subtitle: str = "Weekend Papers",
                 images: dict | None = None,
                 file_paths: dict | None = None) -> str:
    """Return a complete HTML email document."""
    n = len(articles)
    date_kr = f"{issue_date.year}. {issue_date.month:02d}. {issue_date.day:02d}"
    email_titles = issue.titles_for("email")
    thumbs = (images or {}).get("thumbs", {}) or {}
    rows = "".join(
        _article_row(
            a, i, i == n,
            email_titles[i - 1] if i - 1 < len(email_titles) else None,
            thumbs[i][0] if i in thumbs else None,
            file_paths,
        )
        for i, a in enumerate(articles, 1)
    )

    # Preheader: shows in the inbox list. Uses hidden text, the standard trick.
    preheader = f"{issue.cover_line} — {issue.standfirst}"[:150]

    cover = (images or {}).get("cover")
    cover_html = ""
    masthead_html = ""
    if not cover:
        masthead_html = (
            '<tr><td style="padding:30px 0 0 0;">'
            '<div style="font-family:' + SERIF + ';font-size:88px;line-height:0.88;'
            'font-weight:700;letter-spacing:-0.03em;color:' + INK + ';">LIFE &amp;</div>'
            '</td></tr>'
            '<tr><td style="padding:16px 0 0 0;">'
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
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<title>LIFE &amp; — No. {issue_no:02d} · {esc(subtitle)}</title>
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
                    text-transform:uppercase;color:{ACCENT};font-weight:bold;">
                  No. {issue_no:02d}
                </td>
                <td align="right" style="font-family:{MONO};font-size:11px;
                    letter-spacing:0.16em;text-transform:uppercase;color:{MUTED};">
                  {date_kr} &nbsp;·&nbsp; SEOUL
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- ── masthead ────────────────────────────────────────── -->
        <!--
          A cover photograph already carries LIFE & because the type is
          composited onto it. Printing an 88px masthead above that image gives
          the reader two logos in a row — the exact duplication that made the
          earlier version look wrong. When a cover exists, the image IS the
          masthead and this block is skipped.
        -->
        {masthead_html}

        {cover_html}

        <!-- ── the issue's line ────────────────────────────────── -->
        <tr>
          <td style="padding:26px 0 0 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"
                   style="background:#E7DFD0;border-left:3px solid {ACCENT};">
              <tr>
                <td style="padding:20px 24px 20px 24px;">
                  <div style="font-family:{MONO};font-size:10px;line-height:16px;
                       letter-spacing:0.22em;text-transform:uppercase;color:{ACCENT};">
                    이번 호 &middot; {esc(issue.theme)}
                  </div>
                  {issue_text}
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- ── articles ────────────────────────────────────────── -->
        <tr>
          <td style="padding:44px 0 0 0;">
            <div style="font-family:{MONO};font-size:10px;letter-spacing:0.24em;
                 text-transform:uppercase;color:{MUTED};padding-bottom:22px;
                 border-bottom:1px solid {RULE};">
              이번 주의 {n}편
            </div>
          </td>
        </tr>
        <tr>
          <td style="padding:26px 0 0 0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              {rows}
            </table>
          </td>
        </tr>

        <!-- ── colophon ────────────────────────────────────────── -->
        <tr>
          <td style="padding:6px 0 0 0;border-top:1px solid {RULE};">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="padding:20px 0 0 0;font-family:{MONO};font-size:10px;
                    line-height:17px;letter-spacing:0.16em;text-transform:uppercase;
                    color:{MUTED};">
                  LIFE &amp; &mdash; {esc(subtitle)}<br>
                  매주 금요일 아침에 도착합니다 
                </td>
                <td align="right" style="padding:20px 0 0 0;font-family:{MONO};
                    font-size:10px;line-height:17px;letter-spacing:0.16em;
                    text-transform:uppercase;color:{MUTED};">
                  WEEKEND DESK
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
