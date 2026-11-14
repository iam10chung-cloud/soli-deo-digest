"""Manual overrides for the two lines a person actually wants to control.

The cover line is the one piece of copy that cannot be automated well. It is a
*whole-issue* judgement: "what is this week about" is not derivable from eight
headlines, and an anchor taken from whichever article happened to supply the
photograph is actively wrong — a picture of a Bangkok street cannot summarise an
issue about walking.

So the override file wins over everything: over the LLM, over the anchor, over
the extractive fallback.

    cover.txt
    ─────────
    가을, 서두르지 않는 걸음
    이번 주 여덟 편은 걷는 일과 머무는 일에 대한 기록입니다.

Line 1 is the cover line, line 2 the standfirst. Anything after a blank line is
a comment and is ignored, so the file can carry its own instructions.

This module never raises: a missing or unreadable file simply means "no
override", and the caller falls back to generated copy.
"""

from __future__ import annotations

import re

import os
from dataclasses import dataclass, field

# .life-cover is checked BEFORE cover.txt on purpose. Replacing the folder with
# a fresh zip overwrites cover.txt (it ships in every release), which is how a
# hand-set photo path silently reverted to the template. Nothing ships a
# .life-cover, so settings written there survive an update.
DEFAULT_NAMES = (".life-cover", "cover.txt")


@dataclass
class Override:
    cover_line: str = ""
    standfirst: str = ""
    # Optional third line: which photograph to use as the cover.
    #   photo: 3      -> article 3 of the issue
    #   photo: 3.png  -> that image file
    photo: str = ""
    sources: list = field(default_factory=list)

    @property
    def used(self) -> bool:
        # Any of the three fields counts. A file containing only `photo:` is a
        # valid instruction ("use this picture"); gating on the cover line made
        # that silently do nothing.
        return bool(self.cover_line or self.photo)

    @property
    def wants_photo(self) -> bool:
        return bool(self.photo)


def _candidate_paths(explicit: str | None) -> list[str]:
    """Where to look, most specific first.

    An explicit --cover flag wins. Otherwise look beside the script, then in the
    working directory, so it works whether the job runs from the repo root or a
    subdirectory.
    """
    paths: list[str] = []
    if explicit:
        paths.append(explicit)

    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(here)
    for base in (os.getcwd(), repo):
        for name in DEFAULT_NAMES:
            paths.append(os.path.join(base, name))
    return paths


def _looks_like_path(v: str) -> bool:
    """True if a value plausibly names an image rather than being prose."""
    if not v:
        return False
    if v.isdigit():
        return True
    if v.startswith("http"):
        return True
    if " " in v or "\t" in v:
        return False
    return bool(re.search(r"\.[A-Za-z0-9]{2,5}$", v))


def _clean_photo(value: str) -> str:
    """Tidy a photo spec typed by hand.

    Handles the things people actually write:
      # photo: assets/a.png        -> assets/a.png
      photo: assets/a.png   # 메모   -> assets/a.png
      photo: "assets/a.png"        -> assets/a.png
      photo: assets\a.png          -> assets/a.png   (Windows separator)
    """
    v = (value or "").strip()
    # a trailing inline comment
    v = re.split(r"\s+#", v)[0].strip()
    # wrapping quotes
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    # Windows path separator -> forward slashes
    v = v.replace("\\", "/")
    v = v.strip()

    # The shipped template writes examples as
    #   # photo: assets/summer.png     저장소 안의 이미지 (권장)
    # so once the hash is stripped there is a Korean explanation glued to the
    # path. A real path has no whitespace, so cut at the first run of 2+ spaces
    # or any space followed by a non-ASCII character.
    v = re.split(r"\s{2,}|\s+(?=[^\x00-\x7F])", v)[0]
    return v.strip()


def _parse(text: str) -> Override:
    lines: list[str] = []
    photo = ""

    # Two jobs, one pass: collect the two content lines, and pick the photo.
    #
    # `photo:` is metadata and may appear anywhere, so it is skipped when
    # counting content lines. Commented examples are considered only when no
    # plain `photo:` line exists (see below).
    plain_photo = None      # value of an uncommented photo: line (may be "")
    commented = []          # values from commented examples

    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue

        is_comment = line.startswith("#")
        probe = line.lstrip("#").strip() if is_comment else line

        if probe.lower().startswith("photo:"):
            value = _clean_photo(probe.split(":", 1)[1].strip())
            if is_comment:
                if _looks_like_path(value):
                    commented.append(value)
            elif plain_photo is None:
                plain_photo = value
            continue

        # A comment that is not a photo line is explanatory text, not content.
        # Reading it as a cover line is how the template's own instructions end
        # up printed on the cover.
        if is_comment:
            continue

        # Do NOT break after the second content line. The template places
        # `photo:` BELOW the two text lines, so stopping early silently lost it.
        # The file is a handful of lines; scan it all.
        if len(lines) < 2:
            lines.append(line)

    if plain_photo is not None:
        photo = plain_photo
    elif commented:
        photo = commented[0]

    cover = lines[0] if len(lines) > 0 else ""
    stand = lines[1] if len(lines) > 1 else ""
    return Override(cover_line=cover[:80], standfirst=stand[:160],
                    photo=(photo or "")[:200])

def load(explicit: str | None = None) -> Override:
    """Read the override file(s), merging by field.

    Returning the first usable file was wrong: once `.life-cover` gained
    priority, a `.life-cover` holding only a cover line silently discarded the
    photo path in `cover.txt`. The user then saw an article photo and no
    explanation, because from the code's point of view nothing was specified.

    So merge instead. Files are ordered most-specific first; for each field the
    first non-empty value wins.
    """
    merged = Override()
    sources = []

    seen = set()
    for path in _candidate_paths(explicit):
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                parsed = _parse(fh.read())
        except (FileNotFoundError, IsADirectoryError, PermissionError):
            continue
        except Exception:
            continue

        if not parsed.used:
            continue

        if not merged.cover_line and parsed.cover_line:
            merged.cover_line = parsed.cover_line
        if not merged.standfirst and parsed.standfirst:
            merged.standfirst = parsed.standfirst
        if not merged.photo and parsed.photo:
            merged.photo = parsed.photo
        sources.append(os.path.basename(path))

    if sources:
        merged.source_path = sources[0]
        merged.sources = sources

    return merged


def write_template(path: str, cover_line: str = "", standfirst: str = "") -> bool:
    """Write a ready-to-edit file, pre-filled with this week's generated copy.

    This is the point of the feature: the automatic line is a starting point a
    person adjusts, not a final answer they have to accept.
    """
    body = [
        cover_line or "가을, 서두르지 않는 걸음",
        standfirst or "이번 주 여덟 편은 걷는 일과 머무는 일에 대한 기록입니다.",
        "",
        "# ─────────────────────────────────────────────────────────────",
        "# 표지 문구를 직접 고치는 파일입니다.",
        "#",
        "#   1번째 줄  커버라인 — 표지에 크게 들어갑니다",
        "#   2번째 줄  스탠드퍼스트 — 커버라인 아래 한 줄",
        "#",
        "# 이 파일이 있으면 프로그램이 만든 문구보다 우선합니다.",
        "# 두 줄을 지우고 저장하면 자동 생성으로 돌아갑니다.",
        "#",
        "# 커밋하면 다음 실행부터 적용됩니다.",
        "# ─────────────────────────────────────────────────────────────",
    ]
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(body) + "\n")
        return True
    except Exception:
        return False
