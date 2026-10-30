"""Copy generation — editor's opening, cover line, standfirst, titles, notes.

The magazine's voice is: quiet, prayerful, unhurried. No exclamation marks,
no hype, no sermonising. The prompts below encode that, because it is much
easier to keep a voice consistent in a prompt than to fix it afterwards.

Provider order
--------------
1. Gemini (GEMINI_API_KEY) — cheap, excellent Korean, generous free tier
2. OpenAI (OPENAI_API_KEY) — fallback
3. No key — deterministic extraction. Still produces a usable issue, but every
   generated field is marked so the reader/editor knows it is a placeholder.

The `copy_engine` field is always recorded honestly in the output. Never let the
system claim it wrote something it didn't.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

from .collect import Article
from .tone import topic_label

# ---------------------------------------------------------------------------
# prompts
# ---------------------------------------------------------------------------

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

VOICE = """당신은 가톨릭 주간 큐레이션지 'Soli Deo'(오직 하느님께)의 편집장입니다.
한 주의 가톨릭 기사·칼럼·묵상 글을 골라, 종이 매거진처럼 읽히는 한 권의 호로 묶습니다.

문체 원칙:
- 조용하고 묵상적이며, 설교하지 않습니다.
- 감탄부호를 쓰지 않습니다. '필수', '대박', '충격' 같은 말을 쓰지 않습니다.
- 신앙 어휘(은총, 성령, 전례, 묵상)는 정확하게, 아껴서 씁니다.
- 명령하지 않고 초대합니다. '~하세요'보다 '~하는 저녁', '~로의 문'.
- 15자 내외의 짧은 제목은 명사구로 끝냅니다. 서술형 종결('~한다')을 피합니다.
- 큐레이터 노트는 기사 요약에 머물지 않고, 이 글이 이번 주 우리에게 왜
  울림이 오는지 한 줄의 통찰을 더합니다."""


def _register_block(voice_key: str | None) -> str:
    """Turn the chosen register into prompt text with worked examples.

    Examples matter more than adjectives. "감각적으로 써주세요" moves an LLM
    almost not at all; three before/after pairs move it decisively.
    """
    from .titles import register as _reg
    r = _reg(voice_key)
    ex = "\n".join(f'  · "{a}"  ->  "{b}"' for a, b in r.examples)
    return (
        f"이번 호의 제목 음성: **{r.label}**\n"
        f"{r.instruction}\n\n"
        f"음성 예시 (원문 헤드라인 -> 이 매거진의 제목):\n{ex}"
    )


def _concept_block(concept: str) -> str:
    """Tie the whole issue — opening, cover line, section 1 — to the week's theme.

    The theme is written by the editor in concept.txt before collection. The
    copy must read as if it grew from that sentence, not from six loose
    headlines.
    """
    if not concept:
        return ""
    return (
        f"**이번 주 테마**: \"{concept}\"\n"
        "opening 과 cover_line 은 반드시 이 테마를 관통해야 합니다.\n\n"
    )


def _anchor_block(anchor_title: str) -> str:
    """Instruction tying the cover line to the story the photo belongs to.

    A cover photograph is chosen before the copy is written. If the line is
    composed in ignorance of the picture, the magazine reads as "prayer" over
    a photograph of a football match. When an anchor exists, the cover line
    must describe it.
    """
    if not anchor_title:
        return ""
    return (
        "**중요**: 이번 호 표지 사진은 아래 기사에서 가져옵니다.\n"
        f"\"{anchor_title}\"\n"
        "cover_line 은 반드시 이 기사의 장면을 가리켜야 합니다. "
        "무관한 추상어(예: '기도하는 사람들')를 쓰지 마세요."
    )


def _articles_block(articles: list[Article]) -> str:
    lines = []
    for i, a in enumerate(articles, 1):
        body = (a.body or a.summary_raw or "")[:700]
        lines.append(
            f"{i}. 제목: {a.title_key}\n"
            f"   매체: {a.source_name} | 주제: {topic_label(a.topic)}\n"
            f"   내용: {body}"
        )
    return "\n\n".join(lines)


PROMPT = """{voice}

{register_block}

{concept_block}아래 {n}편의 기사를 묶어 이번 주 'Soli Deo' 주간호의 편집 초안을 만드세요.

{articles}

{anchor_block}
다음 JSON만 출력하세요. 설명이나 마크다운 코드블록 없이 JSON 객체 하나만.

{{
  "opening": "에디터의 서두 — 3~4문장(120~200자). 이번 주 테마와 기사들을 관통하는 짧은 묵상이나 안부. 존댓말로. 마지막 문장이 이번 호를 읽도록 초대합니다",
  "theme": "이번 호를 관통하는 한 단어 주제 (예: 성실한 침묵, 말씀의 자리, 일상의 기도)",
  "cover_line": "표지 커버라인 — 12~22자, 명사구나 짧은 구. 문장부호 없음",
  "standfirst": "스탠드퍼스트 — 35~55자, 이번 호를 한 문장으로. 마침표로 끝냄",
  "articles": [
    {{
      "index": 1,
      "title_long": "긴 제목 — 한글 기준 최대 44자(2줄). 여유가 있을 때 쓸 제목",
      "title_medium": "중간 제목 — 한글 기준 최대 32자. 기본값",
      "title_short": "짧은 제목 — 한글 기준 최대 16자. 좁은 자리에 쓸 제목",
      "note": "큐레이터 노트 — 1~2문장(60~110자). 이 기사가 이번 주 우리에게 왜 울림을 주는지."
    }}
  ]
}}

세 제목은 길이만 다르고 같은 기사·같은 음성을 유지해야 합니다.
짧은 제목은 단순히 잘라낸 것이 아니라 그 자체로 완결된 제목이어야 합니다.
'…'로 끝내지 마세요."""


# ---------------------------------------------------------------------------
# provider calls
# ---------------------------------------------------------------------------

def _call_gemini(prompt: str, api_key: str, timeout: int = 180):
    """Call Gemini. Returns (text_or_None, error_message_or_None).

    Returning the reason matters: an earlier version swallowed every failure
    into None, so a wrong model name or a disabled API produced the warning
    "LLM 키가 없어 추출 요약으로 대체했습니다" — which is a lie that sends the
    user looking for a key that was already set correctly. The caller now
    prints what actually happened.

    API shape (2026): POST /v1beta/interactions, model gemini-3.8-flash.
    The old models/<m>:generateContent path and gemini-2.0-flash are dead.
    """
    try:
        import requests
    except ImportError:
        return None, "requests 패키지가 없습니다 (pip install -r requirements.txt)"

    if not api_key or not api_key.strip():
        return None, "GEMINI_API_KEY 값이 비어 있습니다"

    key = api_key.strip()
    if not key.startswith("AIza"):
        # Auth keys created after May 2026 can start differently, so this is a
        # hint, not a rejection.
        pass

    model = os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    url = "https://generativelanguage.googleapis.com/v1beta/interactions"

    payload = {
        "model": model,
        "input": prompt,
        "response_format": {"type": "text", "mime_type": "application/json"},
        "generation_config": {
            "temperature": 0.9,
            "max_output_tokens": 4096,
            "thinking_level": "low",
        },
    }

    try:
        resp = requests.post(
            url,
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json=payload,
            # (connect, read). A single number applies to both phases, so a
            # slow generation burned the connect budget too and surfaced as a
            # bare ReadTimeout with no hint that the request was simply long.
            timeout=(15, timeout),
        )
    except Exception as exc:
        name = type(exc).__name__
        if "Timeout" in name:
            return None, f"응답 지연 ({timeout}초 초과) — {name}"
        return None, f"네트워크 오류: {name}"

    if resp.status_code == 200:
        text = _extract_text(resp.json())
        if not text:
            return None, "응답은 왔지만 텍스트를 찾지 못했습니다 (응답 구조 변경 가능성)"
        return text, None

    # Turn the API's own error body into something actionable.
    detail = ""
    try:
        body = resp.json()
        err = body.get("error", {}) if isinstance(body, dict) else {}
        detail = err.get("message", "") or str(body)[:200]
    except Exception:
        detail = (resp.text or "")[:200]

    if resp.status_code == 400:
        hint = "키가 잘못됐거나 요청 형식이 맞지 않습니다"
    elif resp.status_code == 401 or resp.status_code == 403:
        hint = "키가 거부됐습니다. AI Studio에서 상태를 확인하세요"
    elif resp.status_code == 404:
        hint = f"모델 '{model}'을 찾을 수 없습니다. GEMINI_MODEL을 확인하세요"
    elif resp.status_code == 429:
        hint = "무료 한도 초과. 잠시 후 다시 시도하세요"
    else:
        hint = f"HTTP {resp.status_code}"

    return None, f"{hint} — {detail}"[:300]


def _extract_text(data) -> str | None:
    """Pull generated text out of a Gemini response.

    Handles both the current Interactions shape and the legacy generateContent
    shape, because the former has already changed once.
    """
    if not isinstance(data, dict):
        return None

    steps = data.get("steps")
    if isinstance(steps, list):
        chunks = []
        for step in steps:
            if not isinstance(step, dict):
                continue
            content = step.get("content")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and isinstance(block.get("text"), str):
                        chunks.append(block["text"])
            elif isinstance(step.get("text"), str):
                chunks.append(step["text"])
        if chunks:
            return "".join(chunks)

    if isinstance(data.get("output_text"), str):
        return data["output_text"]

    try:
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        if text:
            return text
    except (KeyError, IndexError, TypeError):
        pass

    return None

def _call_openai(prompt: str, api_key: str, timeout: int = 180):
    """Call OpenAI. Returns (text_or_None, error_message_or_None)."""
    try:
        import requests
    except ImportError:
        return None, "requests 패키지가 없습니다"

    if not api_key or not api_key.strip():
        return None, "OPENAI_API_KEY 값이 비어 있습니다"

    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    try:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key.strip()}"},
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.9,
                "response_format": {"type": "json_object"},
            },
            timeout=(15, timeout),
        )
    except Exception as exc:
        name = type(exc).__name__
        if "Timeout" in name:
            return None, f"응답 지연 ({timeout}초 초과) — {name}"
        return None, f"네트워크 오류: {name}"

    if resp.status_code == 200:
        try:
            return resp.json()["choices"][0]["message"]["content"], None
        except (KeyError, IndexError, TypeError):
            return None, "응답 구조를 해석하지 못했습니다"

    if resp.status_code == 401:
        hint = "키가 거부됐습니다"
    elif resp.status_code == 429:
        hint = "한도 초과"
    elif resp.status_code == 404:
        hint = f"모델 '{model}'을 찾을 수 없습니다"
    else:
        hint = f"HTTP {resp.status_code}"
    return None, hint


def _extract_json(text: str) -> dict | None:
    if not text:
        return None
    text = text.strip()
    # tolerate ```json fences even though we ask for raw JSON
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                return None
    return None


# ---------------------------------------------------------------------------
# deterministic fallback — no API key
# ---------------------------------------------------------------------------

_FALLBACK_COVER = {
    "vatican":  "로마의 소식",
    "society":  "세상 안의 교회",
    "spirit":   "성실한 침묵",
    "etc":      "오직 하느님께",
}


def _fallback_title(a: Article, voice: str | None = None) -> str:
    """Trim a headline to something that reads like a magazine title.

    No LLM means we cannot rewrite, only cut — so the rules are conservative:

    1. Drop ALL bracket-quote characters. Keeping them creates unbalanced pairs
       the moment the title is shortened: "'반나절 정동 산책" (opening quote, no
       closing) is a typo on the page. Removing quotes entirely is always
       readable, which is what matters for a degraded path.
    2. Split on clause separators and keep the LONGEST segment. Taking the first
       segment produced "유쌤의 행복에세이" from a headline whose subject came after
       the dash.
    3. Never cut mid-word, mid-bracket, or after a dangling separator.
    """
    t = _shapen_for_voice(a.title_key, voice)
    # every flavour of quote, gone
    t = re.sub(r"[\"'“”‘’„「」『』]", "", t)
    t = re.sub(r"[?？!]+$", "", t)

    # greatest-length clause, ignoring stubs
    segments = [s.strip() for s in re.split(r"[…\.]{2,}|·|:|!|\?|\s-\s|-", t)]
    segments = [s.strip(" ,·-—") for s in segments if len(s.strip(" ,·-—")) >= 6]
    if segments:
        t = max(segments, key=len)

    # interior ellipsis reads as a typo; collapse it
    t = re.sub(r"\s*[…\u2025\u22ef]+\s*", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" ,·-—:;")

    if len(t) <= 32:
        return t

    cut = t[:32]
    # back off to a word boundary
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    # do not leave an unclosed parenthesis behind
    if cut.count("(") > cut.count(")"):
        cut = cut[: cut.rfind("(")]
    cut = cut.rstrip(" ,·-—:;(")
    return cut + "…"


def _shorten(text: str, cols: int) -> str:
    """Trim to a column budget without an ellipsis (titles must be complete)."""
    from .titles import trim_to
    return trim_to(text, cols, ellipsis=False)


# Register-shaped rewriting for the no-LLM path.
# We cannot invent a new title without a model, but we CAN drop the parts of a
# wire headline that make it read like a wire headline: the source prefix, the
# explanatory tail after an em dash, the outlet's own label in brackets.
_TAIL_AFTER_DASH = re.compile(r"\s*[—–]\s*[^—–]{4,}$")
_LEAD_LABEL = re.compile(r"^\[(?:단독|종합|기획|르포|포토|영상|속보|인터뷰|특집)\]\s*")


def _shapen_for_voice(text: str, voice: str | None) -> str:
    """Cheap register shaping available without an LLM."""
    from .titles import DEFAULT_REGISTER
    v = (voice or DEFAULT_REGISTER).lower()
    t = _LEAD_LABEL.sub("", text or "")

    if v in ("quiet", "poetic"):
        t = _TAIL_AFTER_DASH.sub("", t)          # drop the explainer clause
        t = re.sub(r"\s*[\"“”'‘’]", "", t)     # quotes add noise
    if v == "poetic":
        # a poetic title names one thing; drop parentheticals and lists
        t = re.sub(r"\([^)]*\)", "", t)
        t = re.split(r"[,·]", t)[0]
    return re.sub(r"\s+", " ", t).strip(" ,·-—:;")


def _fallback_title_from(text: str, cols: int = 20) -> str:
    """Condense a headline into a cover line without an LLM.

    A cover line is a noun phrase, not a sentence: strip the source suffix,
    the explainer tail after a dash, and quotes, then trim to a column budget.
    """
    from .titles import trim_to
    t = _LEAD_LABEL.sub("", text or "")
    t = _TAIL_AFTER_DASH.sub("", t)
    t = re.sub(r"[\"'“”‘’]", "", t)
    t = re.sub(r"\s+", " ", t).strip(" ,·-—:;")
    # drop a leading clause that is usually a person or outlet attribution
    return trim_to(t, cols, ellipsis=False)


def _fallback_note(a: Article) -> str:
    """Write a note from whatever the feed actually gave us.

    The hard case: Google News often supplies a summary that is the headline
    plus the outlet name and nothing else. There is no prose to summarise, and
    the honest answer is an EMPTY note — the renderer then omits the line.

    An earlier version filled this gap with generated lines like
    "국내 여행, 산책 코스의 이번 주 기록". That is worse than nothing: it looks
    like a templating bug, it repeats across the issue, and it teaches the
    reader to skip the space where real notes appear. Padding is not content.
    """
    src = (a.body or a.summary_raw or "").strip()
    if not src:
        return ""

    def _flat(s: str) -> str:
        return re.sub(r"[^0-9a-z가-힣]+", "", s.lower())

    head = _flat(a.title_key)
    flat = _flat(src)

    # Does the summary add anything beyond the headline?
    if head and flat.startswith(head[:24]):
        remainder = flat[len(head[:24]):]
        if len(remainder) < 40:
            return ""
        # there IS prose after the headline — surface it without the repeat
        prose = src
        idx = prose.find(a.title_key[:24])
        if idx >= 0:
            prose = prose[idx + len(a.title_key[:24]):]
        prose = prose.strip(" -–—|·…")
        if len(prose) < 25:
            return ""
        src = prose

    parts = re.split(r"(?<=[.。!?])\s+", src)
    note = " ".join(parts[:2]).strip()
    if len(note) < 20:
        return ""
    if len(note) > 160:
        note = note[:155].rstrip() + "…"
    return note


def _fallback(articles: list[Article], anchor_title: str = "",
              concept_text: str = "") -> dict:
    topic_counts: dict[str, int] = {}
    for a in articles:
        topic_counts[a.topic] = topic_counts.get(a.topic, 0) + 1
    dominant = max(topic_counts, key=topic_counts.get) if topic_counts else "etc"

    # With no LLM we cannot write new copy, but the cover line still must not
    # contradict the photograph. If an anchor exists, derive the line from that
    # story's own title rather than a generic topic phrase.
    if anchor_title:
        cover = _fallback_title_from(anchor_title, 20)
        theme_text = cover
    else:
        cover = _FALLBACK_COVER.get(dominant, _FALLBACK_COVER["etc"])
        theme_text = topic_label(dominant)

    opening = ""
    if concept_text:
        opening = (f"이번 주 테마는 '{concept_text}'입니다. "
                   f"{len(articles)}편의 글을 담아 주일을 준비합니다.")

    return {
        "opening": opening,
        "theme": theme_text,
        "cover_line": cover,
        "standfirst": (f"이번 주 {len(articles)}편. "
                       f"{theme_text}에서 시작하는 한 주의 묵상입니다."),
        "articles": [
            {"index": i, "title": _fallback_title(a), "note": _fallback_note(a)}
            for i, a in enumerate(articles, 1)
        ],
    }


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------

@dataclass
class ComposedIssue:
    theme: str
    cover_line: str
    standfirst: str
    engine: str          # "gemini" | "openai" | "extractive"
    # 에디터의 서두 — 메일 상단의 짧은 묵상. 생성 실패 시 빈 값이고,
    # 빈 값이면 렌더러가 블록 자체를 생략한다. 뒤쪽에 두는 것은 기본값이
    # 없는 네 필드의 위치를 지키기 위해서다(images.py 등이 위치 인자로
    # ComposedIssue("", "", "", "") 를 만들 수 있다).
    opening: str = ""
    voice: str = "sensory"
    # one title per surface — the composer solves each slot, the renderers read
    # it. This is why the email and the web preview can each carry a full title
    # instead of one being a truncation of the other.
    titles_web: list[str] = field(default_factory=list)
    titles_email: list[str] = field(default_factory=list)
    titles_md: list[str] = field(default_factory=list)
    article_titles: list[str] = field(default_factory=list)   # == titles_web
    article_notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # When the cover carries a photograph from a specific story, the cover line
    # must describe that story. Set by the caller after images are collected.
    cover_anchor: str = ""
    cover_source: str = ""   # "manual" | "anchor" | "topic"

    def titles_for(self, slot: str) -> list[str]:
        return {"web": self.titles_web, "email": self.titles_email,
                "md": self.titles_md}.get(slot, self.titles_web)


def compose(articles: list[Article], prefer: str | None = None,
            allow_llm: bool = True, voice: str | None = None,
            anchor_title: str = "", concept_text: str = "") -> ComposedIssue:
    """Generate the issue's copy. Never raises.

    `voice` selects the title register (titles.REGISTERS). Each article ends up
    with three length variants and every render slot picks the longest that
    fits its own budget, so no surface is a truncation of another.
    `concept_text` is the editor's weekly theme from concept.txt — the opening
    note and cover line are written to pass through it.
    """
    from .titles import DEFAULT_REGISTER, choose
    voice = (voice or DEFAULT_REGISTER).lower()
    warnings: list[str] = []
    data: dict | None = None
    engine = "extractive"

    if allow_llm:
        prompt = PROMPT.format(voice=VOICE, n=len(articles),
                               register_block=_register_block(voice),
                               concept_block=_concept_block(concept_text),
                               anchor_block=_anchor_block(anchor_title),
                               articles=_articles_block(articles))

        order = []
        if prefer in (None, "gemini") and os.environ.get("GEMINI_API_KEY"):
            order.append(("gemini", os.environ["GEMINI_API_KEY"], _call_gemini))
        if prefer in (None, "openai") and os.environ.get("OPENAI_API_KEY"):
            order.append(("openai", os.environ["OPENAI_API_KEY"], _call_openai))
        if not order:
            # Distinguish "no key configured" from "the preferred provider was
            # skipped". Both exist and they need different fixes.
            if prefer == "gemini" and not os.environ.get("GEMINI_API_KEY"):
                warnings.append("GEMINI_API_KEY가 설정되지 않았습니다")
            elif prefer == "openai" and not os.environ.get("OPENAI_API_KEY"):
                warnings.append("OPENAI_API_KEY가 설정되지 않았습니다")
            else:
                warnings.append("LLM 키가 없어 추출 요약으로 대체했습니다 (제목은 다듬어지지 않습니다)")

        for name, key, fn in order:
            raw, err = fn(prompt, key)
            if err:
                # Print the actual reason. "키가 없습니다" when a key IS set is
                # the single most confusing thing this program can say.
                warnings.append(f"{name}: {err}")
                continue
            parsed = _extract_json(raw) if raw else None
            if parsed and parsed.get("cover_line"):
                data, engine = parsed, name
                warnings.append(f"{name} 사용 — 서두·제목·커버라인 생성")
                break
            warnings.append(
                f"{name}: 응답을 JSON으로 해석하지 못했습니다 "
                f"(받은 길이 {len(raw or '')}자)"
            )

    if data is None:
        data = _fallback(articles, anchor_title, concept_text)

    # map article copy back by index; tolerate off-by-one and missing entries
    by_index = {}
    for entry in data.get("articles", []) or []:
        try:
            by_index[int(entry.get("index", 0))] = entry
        except (TypeError, ValueError):
            continue

    titles_web, titles_email, titles_md, notes = [], [], [], []
    for i, a in enumerate(articles, 1):
        entry = by_index.get(i, {})

        # Collect whatever lengths the model returned. Older prompt shapes used a
        # single "title" key, so accept that too and treat it as medium.
        raw_variants = {
            "long": (entry.get("title_long") or "").strip(),
            "medium": (entry.get("title_medium") or entry.get("title") or "").strip(),
            "short": (entry.get("title_short") or "").strip(),
        }
        note = (entry.get("note") or "").strip() or _fallback_note(a)

        # If the model returned nothing usable, synthesise variants from the
        # headline at three lengths — still register-shaped via _fallback_title.
        if not any(raw_variants.values()):
            base = _fallback_title(a, voice)
            raw_variants = {
                "long": _shorten(base, 44),
                "medium": _shorten(base, 32),
                "short": _shorten(base, 16),
            }

        web_title = choose(raw_variants, _fallback_title(a, voice), "web")
        email_title = choose(raw_variants, _fallback_title(a, voice), "email")
        md_title = choose(raw_variants, _fallback_title(a, voice), "md")

        titles_web.append(web_title)
        titles_email.append(email_title)
        titles_md.append(md_title)
        notes.append(note)

        # keep every variant on the article so --explain-titles can show the fit
        a.title_variants = {k: v for k, v in raw_variants.items() if v}
        a.korean_title = web_title
        a.digest_note = note

    opening = (data.get("opening") or "").strip()
    if not opening and concept_text:
        opening = (f"이번 주 테마는 '{concept_text}'입니다. "
                   f"{len(articles)}편의 글을 담아 주일을 준비합니다.")

    cover = (data.get("cover_line") or "").strip() or _FALLBACK_COVER["etc"]
    standfirst = (data.get("standfirst") or "").strip()
    if not standfirst:
        standfirst = f"이번 주 {len(articles)}편. 주일을 준비하는 가톨릭 큐레이션."
    theme = (data.get("theme") or "").strip() or topic_label(articles[0].topic if articles else "etc")

    return ComposedIssue(
        opening=opening,
        theme=theme,
        cover_line=cover,
        standfirst=standfirst,
        engine=engine,
        voice=voice,
        cover_anchor=anchor_title,
        titles_web=titles_web,
        titles_email=titles_email,
        titles_md=titles_md,
        article_titles=titles_web,
        article_notes=notes,
        warnings=warnings,
    )
