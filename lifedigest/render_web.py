"""Browser preview rendering — the LIFE & typographic system, as a web page.

This is what you look at before sending. It deliberately does NOT reuse the
email markup: the email is a degraded version of the design, and reviewing a
degraded version tells you nothing about whether the issue is good.

The right pane shows the actual email HTML in an iframe, so you can check both
at once — but the left pane is where the editorial judgement happens.
"""

from __future__ import annotations

import html
import json
from datetime import datetime

from .compose import ComposedIssue
from .collect import Article
from .tone import topic_label

LIFESTYLE_TOPICS = {"sleep", "food", "move", "mind", "skin"}


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


EMAIL_FIT_SCRIPT = r"""<script>
(function(){
  // The email is a fixed 632px document. Rather than guess a height (which
  // clipped articles 05-08 and the colophon), read the real scrollHeight once
  // the iframe has painted, and scale the whole thing down when the viewport
  // is narrower than the document.
  var EMAIL_W = 632;
  var iframe = document.getElementById('emailView');
  var box = iframe && iframe.parentElement;

  function fitEmail(){
    if(!iframe || !box) return;
    var doc;
    try{ doc = iframe.contentDocument || iframe.contentWindow.document; }catch(e){ return; }
    if(!doc || !doc.documentElement) return;

    // height: exact content height, no scrollbar, nothing cut
    var h = Math.max(
      doc.documentElement.scrollHeight || 0,
      doc.body ? doc.body.scrollHeight : 0
    );
    if(h > 200){
      iframe.style.height = h + 'px';
      box.style.height = h + 'px';
    }

    // width: scale proportionally if the frame is narrower than the document
    var avail = box.clientWidth || box.parentElement.clientWidth;
    if(avail > 0 && avail < EMAIL_W){
      var s = avail / EMAIL_W;
      iframe.style.transform = 'scale(' + s + ')';
      box.style.height = (h * s) + 'px';
    } else {
      iframe.style.transform = 'none';
    }
  }

  iframe.addEventListener('load', function(){
    fitEmail();
    setTimeout(fitEmail, 120);      // after web-font metrics settle
    setTimeout(fitEmail, 600);
  });
  window.addEventListener('resize', fitEmail);
  fitEmail();
})();
</script>"""


def render_web(articles: list[Article], issue: ComposedIssue, issue_no: int,
               issue_date: datetime, email_relpath: str = "email-preview.html",
               stats: dict | None = None, images: dict | None = None,
               outdir: str | None = None) -> str:
    date_kr = issue_date.strftime("%Y. %m. %d")
    stats = stats or {}

    from .titles import col_width
    web_titles = issue.titles_for("web")

    # The browser preview cannot resolve cid: references (those only exist
    # inside a MIME message). Write the same bytes next to the preview HTML and
    # point <img> at the files, so what the editor reviews is what the reader
    # gets — same crop, same weight, same absence when a fetch failed.
    import os as _os
    imgdir = _os.path.join(outdir or ".", "img")
    cover_src = None
    thumb_src: dict[int, str] = {}
    if images:
        _os.makedirs(imgdir, exist_ok=True)
        cov = images.get("cover")
        if cov:
            name = cov[0].split("@")[0] + ".jpg"
            # prefer the wide copy so the browser does not upscale a 600px asset
            payload = images.get("cover_preview") or cov[1]
            with open(_os.path.join(imgdir, name), "wb") as fh:
                fh.write(payload)
            cover_src = "img/" + name
        for idx, (cid, data) in (images.get("thumbs") or {}).items():
            name = cid.split("@")[0] + ".jpg"
            with open(_os.path.join(imgdir, name), "wb") as fh:
                fh.write(data)
            thumb_src[idx] = "img/" + name

    cards = []
    for i, a in enumerate(articles, 1):
        card_title = web_titles[i - 1] if i - 1 < len(web_titles) else (a.korean_title or a.title)
        tcols = col_width(card_title)
        note_p = (f'<p class="item-note">{esc(a.digest_note)}</p>'
                  if (a.digest_note or "").strip() else "")
        tsrc = thumb_src.get(i)
        thumb_tag = (f'<div class="item-thumb"><img src="{tsrc}" alt=""></div>'
                     if tsrc else "")
        lane = "Lifestyle" if a.topic in LIFESTYLE_TOPICS else "Leisure &amp; Travel"
        cards.append(f"""
      <article class="item">
        <div class="item-n">{i:02d}</div>
        <div class="item-body">
          {thumb_tag}
          <div class="item-meta">
            <span class="lane">{lane}</span>
            <span class="dot">&middot;</span>
            <span>{esc(topic_label(a.topic))}</span>
            <span class="dot">&middot;</span>
            <span>{esc(a.source_name)}</span>
          </div>
          <h3 class="item-title">
            <a href="{esc(a.link)}" target="_blank" rel="noopener">{esc(card_title)}</a>
          </h3>
          {note_p}
          <div class="item-foot">
            <span class="src">{esc(a.source_domain or a.source_name)}</span>
            <span class="dot">&middot;</span>
            <span class="tone">{a.tone_score:+.2f}</span>
            <span class="dot">&middot;</span>
            <span class="cols">{tcols} cols</span>
            <a class="read" href="{esc(a.link)}" target="_blank" rel="noopener noreferrer">Read &rarr;</a>
          </div>
        </div>
      </article>""")

    warnings_html = ""
    if issue.warnings:
        warnings_html = (
            '<div class="warn">' + "<br>".join(esc(w) for w in issue.warnings) + "</div>"
        )

    stat_items = "".join(
        f'<div class="stat"><span class="stat-k">{esc(k)}</span>'
        f'<span class="stat-v">{esc(str(v))}</span></div>'
        for k, v in stats.items()
    )

    cover_block = ""
    if cover_src:
        cover_block = (
            '<figure class="issue-cover">'
            f'<img src="{cover_src}" alt="">'
            '</figure>'
        )

    payload = {
        "theme": issue.theme,
        "cover_line": issue.cover_line,
        "standfirst": issue.standfirst,
        "engine": issue.engine,
        "issue_no": issue_no,
        "issue_date": issue_date.isoformat(),
        "articles": [a.as_dict() for a in articles],
        "stats": stats,
    }

    html_out = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>LIFE &amp; — No. {issue_no:02d} · {esc(issue.cover_line)}</title>
<style>
@font-face{{font-family:'Ultra';src:url('Ultra-400.woff2') format('woff2');font-weight:400;font-display:block}}
@font-face{{font-family:'Zilla Slab';src:url('ZillaSlab-400.woff2') format('woff2');font-weight:400;font-display:block}}
@font-face{{font-family:'Zilla Slab';src:url('ZillaSlab-600.woff2') format('woff2');font-weight:600;font-display:block}}
@font-face{{font-family:'Space Mono';src:url('SpaceMono-400.woff2') format('woff2');font-weight:400;font-display:block}}
@font-face{{font-family:'Space Mono';src:url('SpaceMono-700.woff2') format('woff2');font-weight:700;font-display:block}}

:root{{
  --paper:#EFE8DC; --paper-2:#E7DFD0; --ink:#241C14; --accent:#A87F52;
  --muted:#8C8578; --rule:#D5CAB6;
  --measure:34em; --dur-image:700ms;
  --ultra:'Ultra', Georgia, serif;
  --slab:'Zilla Slab', Georgia, serif;
  --mono:'Space Mono', 'Courier New', monospace;
}}
*{{box-sizing:border-box}}
html,body{{margin:0;padding:0}}
body{{
  background:var(--paper); color:var(--ink);
  font-family:var(--slab);
  -webkit-font-smoothing:antialiased;
  padding:56px 48px 96px;
}}
.wrap{{max-width:1180px;margin:0 auto}}

/* ── masthead ─────────────────────────────────────────────── */
.top{{display:flex;justify-content:space-between;align-items:flex-start;gap:40px;
     border-bottom:2px solid var(--accent);padding-bottom:22px}}
.mast{{font-family:var(--ultra);font-size:clamp(58px,9vw,104px);line-height:.82;
      letter-spacing:-.01em;margin:0;font-weight:400}}
.top-meta{{font-family:var(--mono);font-size:11px;letter-spacing:.2em;
          text-transform:uppercase;color:var(--muted);line-height:2;text-align:right;
          padding-top:8px;white-space:nowrap}}
.top-meta b{{color:var(--accent);font-weight:700}}

/* When a cover is present it already states the cover line, so the header
   collapses to a slim band instead of repeating it at display size. */
.top.slim{{padding-bottom:14px;border-bottom-width:1px;margin-top:26px}}
.top.slim .mast{{font-size:30px;line-height:1;letter-spacing:-.02em}}

/* ── the issue's line ─────────────────────────────────────── */
.issue{{display:grid;grid-template-columns:1fr 300px;gap:56px;
       padding:52px 0 0;align-items:start}}
.eyebrow{{font-family:var(--mono);font-size:11px;letter-spacing:.24em;
         text-transform:uppercase;color:var(--accent);padding-bottom:18px}}
.cover-line{{font-family:var(--slab);font-weight:600;
            font-size:clamp(40px,5.4vw,68px);line-height:1.02;
            letter-spacing:-.022em;margin:0 0 20px;text-wrap:balance}}
.standfirst{{font-family:var(--slab);font-size:20px;line-height:1.65;
            color:#4A4038;margin:0;max-width:660px;text-wrap:pretty}}
.rail{{border-top:1px solid var(--rule);padding-top:16px}}
.stat{{display:flex;justify-content:space-between;align-items:baseline;gap:14px;
      padding:9px 0;border-bottom:1px solid var(--rule);
      font-family:var(--mono);font-size:10px;letter-spacing:.16em;text-transform:uppercase}}
.stat-k{{color:var(--muted)}}
.stat-v{{color:var(--ink);font-weight:700}}
.warn{{margin-top:22px;padding:13px 15px;background:#EADCC4;
      border-left:2px solid var(--accent);
      font-family:var(--mono);font-size:10px;line-height:1.8;
      letter-spacing:.04em;color:#5A4A34}}

.issue.with-cover .cover-line,
.issue.with-cover .eyebrow,
.issue.with-cover .standfirst{{display:none}}
.issue.with-cover{{padding-top:34px}}

/* ── section head ─────────────────────────────────────────── */
.sect{{margin-top:64px;padding-bottom:14px;border-bottom:1px solid var(--ink);
      display:flex;justify-content:space-between;align-items:baseline;
      font-family:var(--mono);font-size:10px;letter-spacing:.24em;
      text-transform:uppercase}}

/* ── article list ─────────────────────────────────────────── */
.items{{padding-top:8px}}
.item{{display:grid;grid-template-columns:64px 1fr;gap:18px;
      padding:32px 0 30px;border-bottom:1px solid var(--rule)}}
.item-n{{font-family:var(--mono);font-size:11px;letter-spacing:.1em;
        color:var(--accent);font-weight:700;padding-top:6px}}
.item-meta{{font-family:var(--mono);font-size:9.5px;letter-spacing:.18em;
           text-transform:uppercase;color:var(--muted);padding-bottom:11px}}
.lane{{color:var(--accent);font-weight:700}}
.dot{{padding:0 7px;opacity:.55}}
.item-title{{margin:0 0 11px;font-family:var(--slab);font-weight:600;
            font-size:31px;line-height:1.16;letter-spacing:-.016em;text-wrap:pretty}}
.item-title a{{color:inherit;text-decoration:none}}
.item-title a:hover{{color:var(--accent)}}
.item-note{{margin:0 0 14px;font-size:16.5px;line-height:1.7;color:#453B33;
           max-width:710px;text-wrap:pretty}}
.item-foot{{font-family:var(--mono);font-size:9.5px;letter-spacing:.16em;
           text-transform:uppercase;color:var(--muted);display:flex;
           align-items:center;gap:2px}}
.tone{{color:var(--accent);font-weight:700}}
.cols{{color:var(--muted)}}
.read{{margin-left:auto;color:var(--muted);text-decoration:none;
      border-bottom:1px solid var(--rule);padding-bottom:2px}}
.read:hover{{color:var(--ink);border-color:var(--ink)}}

/* ── imagery ──────────────────────────────────────────────── */
.issue-cover{{margin:0 0 34px;border-bottom:1px solid var(--rule);padding-bottom:0}}
.issue-cover img{{display:block;width:100%;height:auto}}
.item-thumb{{margin:0 0 16px;overflow:hidden;background:var(--paper-2)}}
.item-thumb img{{display:block;width:100%;max-width:var(--measure);height:auto;
                transition:transform var(--dur-image,none) ease}}
.item:hover .item-thumb img{{transform:scale(1.02)}}

/* ── email preview ────────────────────────────────────────── */
.emailbox{{margin-top:72px;border-top:2px solid var(--accent);padding-top:26px}}
.emailhead{{display:flex;justify-content:space-between;align-items:baseline;
           font-family:var(--mono);font-size:10px;letter-spacing:.22em;
           text-transform:uppercase;color:var(--muted);padding-bottom:20px}}
/* The email document is 632px wide, not 600: the 600px table sits inside an
   outer <td> with 16px left + right padding (600 + 32 = 632). Sizing the iframe
   to 600 clipped every right-aligned line by 16px — the issue strip's date and
   each article's meta row were cut. Frame width = 632 + 16*2 padding = 664.
   Height is set from the iframe's own scrollHeight by the script below;
   the value here is only a first-paint fallback. */
.emailframe{{width:664px;max-width:100%;margin:0 auto;background:#DDD5C6;
            padding:16px;box-shadow:0 1px 2px rgba(40,28,16,.14),0 16px 40px -14px rgba(40,28,16,.38)}}
.emailframe .fitscroll{{position:relative;overflow:hidden}}
.emailframe iframe{{width:632px;height:1800px;border:0;display:block;
                   background:var(--paper);transform-origin:top left;
                   overflow:hidden}}

.foot{{margin-top:64px;padding-top:20px;border-top:1px solid var(--rule);
      font-family:var(--mono);font-size:10px;letter-spacing:.18em;
      text-transform:uppercase;color:var(--muted);line-height:2;
      display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap}}
.foot b{{color:var(--ink);font-weight:700}}

@media (max-width:820px){{
  body{{padding:32px 20px 64px}}
  .issue{{grid-template-columns:1fr;gap:32px}}
  .item{{grid-template-columns:40px 1fr;gap:12px}}
  .item-title{{font-size:24px}}
  .top{{flex-direction:column;gap:18px}}
  .top-meta{{text-align:left}}
}}
</style>
</head>
<body>
<div class="wrap">

  {cover_block}

  <header class="top{" slim" if cover_src else ""}">
    <h1 class="mast">LIFE &amp;</h1>
    <div class="top-meta">
      <b>No. {issue_no:02d} — Weekend Papers</b><br>
      {date_kr} &middot; Seoul<br>
      {len(articles)} articles &middot; copy: {esc(issue.engine)}
    </div>
  </header>

  <section class="issue{" with-cover" if cover_src else ""}">
    <div>
      <div class="eyebrow">이번 호 &middot; {esc(issue.theme)}</div>
      <h2 class="cover-line">{esc(issue.cover_line)}</h2>
      <p class="standfirst">{esc(issue.standfirst)}</p>
    </div>
    <aside class="rail">
      {stat_items}
      {warnings_html}
    </aside>
  </section>

  <section class="sect">
    <span>이번 주의 {len(articles)}편</span>
    <span>score &middot; tone filter</span>
  </section>

  <div class="items">
    {''.join(cards)}
  </div>

  <section class="emailbox">
    <div class="emailhead">
      <span>이메일 버전 &mdash; 600px</span>
      <span>테이블 기반 &middot; 웹폰트 없음</span>
    </div>
    <div class="emailframe">
      <div class="fitscroll">
        <iframe id="emailView" src="{esc(email_relpath)}" title="Email version preview"></iframe>
      </div>
    </div>
  </section>

  <footer class="foot">
    <span>LIFE &amp; &mdash; <b>Weekend Papers</b> &middot; weekly editorial digest</span>
    <span>tone filter &middot; history-aware dedupe</span>
  </footer>

</div>

__EMAIL_FIT_SCRIPT__



<script id="issue-data" type="application/json">{esc(json.dumps(payload, ensure_ascii=False))}</script>
</body>
</html>"""
    return html_out.replace("__EMAIL_FIT_SCRIPT__", EMAIL_FIT_SCRIPT)
