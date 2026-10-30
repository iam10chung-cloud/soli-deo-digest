"""Title fitting — fit the title to the space, not the space to the title.

Two independent problems, deliberately kept separate:

1. **Width** — a Korean character is not one unit wide. Hangul syllables are
   full-width (2 display columns), Latin letters and digits are half-width.
   Counting `len()` makes "SEOUL" (5) look wider than "서울" (2) when it is
   actually narrower in a proportional setting. Everything here measures in
   display columns via `east_asian_width`, so a budget means what it says.

2. **Voice** — the register of the title. A headline can be accurate and still
   read like a wire story. Registers below are the lever; each one is defined by
   concrete before/after examples in the prompt, because adjectives like
   "감각적으로" do nothing to an LLM while examples do everything.

Why variants rather than one string
-----------------------------------
A title that fits the browser preview may not fit the 600px email. Rather than
truncate at render time (which produces "가을볕 내린 언덕 끝, 81년의 숨결이…"
on one surface and something else on another), the composer asks for three
lengths up front, and each surface picks the longest variant that fits its own
slot. Same article, same voice, correctly sized everywhere.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# width measurement
# ---------------------------------------------------------------------------

def char_cols(ch: str) -> int:
    """Display columns for one character (East Asian Width aware)."""
    if ch in "\u200b\u200c\u200d\ufe0f":
        return 0
    ea = unicodedata.east_asian_width(ch)
    if ea in ("W", "F"):        # wide / fullwidth — Hangul, CJK, full-width punctuation
        return 2
    if ea == "A":               # ambiguous — treat narrow in a Latin-first context
        return 1
    return 1


def col_width(text: str) -> int:
    """Display columns of a string."""
    return sum(char_cols(c) for c in (text or ""))


# ---------------------------------------------------------------------------
# slots — the spaces titles have to live in
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Slot:
    key: str
    cols_per_line: int
    max_lines: int
    # short human note, printed by --explain-titles
    note: str = ""

    @property
    def budget(self) -> int:
        return self.cols_per_line * self.max_lines


SLOTS: dict[str, Slot] = {
    # web preview: 31px Zilla Slab in a ~710px column, 2 lines
    "web": Slot("web", 22, 2, "브라우저 프리뷰 — 31px, 2줄"),
    # email: 24px Georgia in a ~530px column, 2 lines
    "email": Slot("email", 20, 2, "이메일 — 24px, 2줄"),
    # markdown archive has no width limit worth respecting
    "md": Slot("md", 40, 3, "Markdown 아카이브"),
}

DEFAULT_SLOT = "web"


# ---------------------------------------------------------------------------
# registers — the voice levers
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Register:
    key: str
    label: str
    instruction: str
    examples: list[tuple[str, str]]   # (원문, 이 음성으로 바꾼 제목)


REGISTERS: dict[str, Register] = {
    "sensory": Register(
        "sensory",
        "감각적",
        "빛·온도·질감·소리·시간대 같은 감각적 단서를 제목 앞쪽에 놓습니다. "
        "형용사 대신 명사로 감각을 만듭니다. '따뜻한'이 아니라 '볕', "
        "'조용한'이 아니라 '아무 소리도 없는'.",
        [
            ("가을볕 내린 언덕 끝, 81년의 숨결이 머무는 집… 부여 '수북로1945'",
             "볕이 오래 머문 집"),
            ("'빨리'보다 '천천히'…Z세대가 슬로우 라이프에 빠진 이유",
             "천천히라는 속도"),
            ("무턱대고 뛰면 관절염 온다…전문의가 밝힌 부상 없는 러닝 습관",
             "무릎이 기억하는 거리"),
        ],
    ),
    "quiet": Register(
        "quiet",
        "담담한",
        "수식 없이 사실만. 고유명사와 숫자를 살리고 나머지는 덜어냅니다. "
        "감정 형용사를 쓰지 않습니다.",
        [
            ("가을볕 내린 언덕 끝, 81년의 숨결이 머무는 집… 부여 '수북로1945'",
             "부여의 오래된 집"),
            ("'빨리'보다 '천천히'…Z세대가 슬로우 라이프에 빠진 이유",
             "느리게 사는 사람들"),
            ("무턱대고 뛰면 관절염 온다…전문의가 밝힌 부상 없는 러닝 습관",
             "다치지 않고 뛰는 법"),
        ],
    ),
    "poetic": Register(
        "poetic",
        "시적",
        "구체적 사물 하나를 남기고 나머지를 지웁니다. 8자 안쪽의 짧은 명사구. "
        "설명하지 않고 지시합니다.",
        [
            ("가을볕 내린 언덕 끝, 81년의 숨결이 머무는 집… 부여 '수북로1945'",
             "81년의 그늘"),
            ("'빨리'보다 '천천히'…Z세대가 슬로우 라이프에 빠진 이유",
             "느림의 표정"),
            ("무턱대고 뛰면 관절염 온다…전문의가 밝힌 부상 없는 러닝 습관",
             "발이 땅을 아는 법"),
        ],
    ),
}

DEFAULT_REGISTER = "sensory"


def register(key: str | None) -> Register:
    return REGISTERS.get((key or DEFAULT_REGISTER).lower(), REGISTERS[DEFAULT_REGISTER])


# ---------------------------------------------------------------------------
# trimming
# ---------------------------------------------------------------------------

# A title should not end on these — they dangle.
_DANGLING = " ,·-—–:;、。…'\"“”‘’([{（【"
# Particles and endings that look unfinished at the end of a title.
_TRAILING_JOSA = re.compile(
    r"(에서|으로|로|에게|께서|부터|까지|보다|처럼|만큼|이라고|라고|라는|이라는|"
    r"하며|하고|해서|하여|되고|있는|없는|하는|한|된|될|인|일)$"
)


def _tidy(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    t = t.strip(_DANGLING)
    # trail-off punctuation reads as an editing mistake in a headline
    t = re.sub(r"[…\.]{1,}$", "", t).strip()
    return t.strip(_DANGLING)


def trim_to(text: str, budget: int, ellipsis: bool = False) -> str:
    """Shorten `text` to at most `budget` display columns.

    Cuts on a word boundary, never mid-syllable, and never leaves a dangling
    particle. An ellipsis is added only when `ellipsis=True` and something was
    actually removed — an unnecessary "…" at the end of a title that fits is
    pure noise.
    """
    t = _tidy(text)
    if col_width(t) <= budget:
        return t

    # walk words, keep the longest prefix that fits
    words = t.split(" ")
    kept: list[str] = []
    used = 0
    for w in words:
        wc = col_width(w) + (1 if kept else 0)
        if used + wc > budget:
            break
        kept.append(w)
        used += wc

    if not kept:
        # one very long word — cut by columns, not by characters
        out, acc = [], 0
        for ch in t:
            c = char_cols(ch)
            if acc + c > budget:
                break
            out.append(ch)
            acc += c
        kept = ["".join(out)]

    candidate = " ".join(kept).rstrip(_DANGLING)
    candidate = _TRAILING_JOSA.sub("", candidate).rstrip(_DANGLING)

    if not candidate:
        return t[:budget]

    if ellipsis:
        # only if we genuinely dropped content, and only if it fits
        if col_width(candidate) < col_width(t) and col_width(candidate) + 2 <= budget + 2:
            candidate += "…"
    return candidate


# ---------------------------------------------------------------------------
# choosing among variants
# ---------------------------------------------------------------------------

def sorted_variants(variants: dict[str, str] | None, fallback: str) -> list[str]:
    """Return variants longest-first, de-duplicated, always including a fallback."""
    seen: set[str] = set()
    out: list[str] = []
    for key in ("long", "medium", "short"):
        v = _tidy((variants or {}).get(key, ""))
        if v and v not in seen:
            out.append(v)
            seen.add(v)
    fb = _tidy(fallback)
    if fb and fb not in seen:
        out.append(fb)
    return out


def choose(title_variants: dict[str, str] | None, fallback: str,
           slot: str | Slot = DEFAULT_SLOT) -> str:
    """Pick the longest variant that fits the slot's budget."""
    s = SLOTS.get(slot, SLOTS[DEFAULT_SLOT]) if isinstance(slot, str) else slot
    for v in sorted_variants(title_variants, fallback):
        if col_width(v) <= s.budget:
            return v
    # nothing fits — trim the richest variant down to the slot
    richest = sorted_variants(title_variants, fallback)[0] if sorted_variants(title_variants, fallback) else _tidy(fallback)
    return trim_to(richest, s.budget)


def report(title_variants: dict[str, str] | None, fallback: str) -> str:
    """Human-readable fit check across every slot — used by --explain-titles."""
    lines = []
    for key, s in SLOTS.items():
        picked = choose(title_variants, fallback, s)
        w = col_width(picked)
        flag = "ok " if w <= s.budget else "OVER"
        lines.append(f"    {flag} {key:<6} {w:>3}/{s.budget:<3} {picked}")
    return "\n".join(lines)
