"""Markdown and JSON output.

Both are written on every run. The JSON is the machine-readable record (it is
what `render_web.py` consumes and what you would feed into other tooling); the
Markdown is the human-readable archive that reads well in a repo or a note app.
"""

from __future__ import annotations

import json
from datetime import datetime

from .compose import ComposedIssue
from .collect import Article
from .tone import topic_label

LIFESTYLE_TOPICS = {"sleep", "food", "move", "mind", "skin"}


def build_payload(articles: list[Article], issue: ComposedIssue, issue_no: int,
                  issue_date: datetime, stats: dict | None = None) -> dict:
    return {
        "publication": "LIFE &",
        "series": "Weekend Papers",
        "issue_no": issue_no,
        "issue_date": issue_date.isoformat(),
        "generated_at": datetime.now().astimezone().isoformat(),
        "theme": issue.theme,
        "cover_line": issue.cover_line,
        "standfirst": issue.standfirst,
        "copy_engine": issue.engine,
        "warnings": issue.warnings,
        "stats": stats or {},
        "articles": [
            {
                "rank": i,
                "korean_title": (issue.titles_for("md")[i - 1]
                                 if i - 1 < len(issue.titles_for("md"))
                                 else (a.korean_title or a.title_key)),
                "title_variants": a.title_variants,
                "original_title": a.title_key,
                "source": a.source_name,
                "source_domain": a.source_domain,
                "link": a.link,
                "published": a.published.isoformat() if a.published else None,
                "topic": a.topic,
                "topic_label": topic_label(a.topic),
                "lane": "lifestyle" if a.topic in LIFESTYLE_TOPICS else "leisure",
                "tone_score": round(a.tone_score, 2),
                "tone_reasons": a.tone_reasons,
                "note": a.digest_note,
            }
            for i, a in enumerate(articles, 1)
        ],
    }


def render_json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_markdown(payload: dict) -> str:
    lines: list[str] = []
    d = payload["issue_date"][:10]
    lines.append(f"# LIFE & — No. {payload['issue_no']:02d} · Weekend Papers")
    lines.append("")
    lines.append(f"**{d}** · 이번 호 · {payload['theme']}")
    lines.append("")
    lines.append(f"## {payload['cover_line']}")
    lines.append("")
    lines.append(payload["standfirst"])
    lines.append("")

    if payload.get("warnings"):
        lines.append("> ⚠ " + " / ".join(payload["warnings"]))
        lines.append("")

    stats = payload.get("stats") or {}
    if stats:
        lines.append("| " + " | ".join(str(k) for k in stats) + " |")
        lines.append("|" + "---|" * len(stats))
        lines.append("| " + " | ".join(str(v) for v in stats.values()) + " |")
        lines.append("")

    # Problems the reader should know about, stated before the articles so they
    # are visible in the GitHub Actions Summary (which shows the first ~22 lines
    # of this file). Burying them in stdout means nobody sees them.
    problems = [
        (k, v) for k, v in (payload.get("stats") or {}).items()
        if k in ("ai cover", "cover error", "photo cover") and str(v) not in ("ai", "photo", "typographic", "none")
    ]
    hard = [(k, v) for k, v in problems if k != "cover"]
    if hard:
        lines.append("**이미지 진단**")
        lines.append("")
        for k, v in hard:
            lines.append(f"- `{k}`: {v}")
        lines.append("")

    for a in payload["articles"]:
        lines.append(f"---")
        lines.append("")
        lines.append(f"### {a['rank']:02d}. {a['korean_title']}")
        lines.append("")
        lane = "Lifestyle" if a["lane"] == "lifestyle" else "Leisure & Travel"
        lines.append(f"*{lane} · {a['topic_label']} · {a['source']} · tone {a['tone_score']:+.2f}*")
        lines.append("")
        if (a.get("note") or "").strip():
            lines.append(a["note"])
            lines.append("")
        lines.append(f"[원문 읽기]({a['link']})")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"*copy engine: {payload['copy_engine']} · LIFE & Weekend Papers*")
    return "\n".join(lines)
