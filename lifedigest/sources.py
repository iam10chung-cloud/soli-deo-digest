"""Feed sources for Soli Deo — 가톨릭 주간 큐레이션판 (2026-10-30).

파이프라인 원칙 (LIFE &에서 검증한 구조를 그대로 이어받는다)
------------------------------------------------------------
1. 컨셉이 먼저다. 이번 주 테마와 검색어를 concept.txt 에 적으면 그 키워드로
   Google News 검색이 자동 추가된다. 파일이 없으면 아래 고정 축만으로 수집.
2. 직접 피드(PUBLICATION_FEEDS)는 "검증된 것만" 담는다. 가톨릭 매체 RSS 후보
   (가톨릭신문·CPBC·바티칸 뉴스 한국어판)를 2026-10-30에 실측했으나 전부
   실패해(아래 DEAD_FEEDS) 현재는 비어 있다. 수집은 Google News 검색 쿼리가
   전담한다 — LIFE & 경험상 컨셉 연동형 검색이 정기 피드보다 안정적이다.
3. 배제 원칙: 성물·상품 판매, 행사·모집 공고, 후원 안내, 기관 업무 보도는
   tone.py 의 하드 차단과 여기의 낮은 base_score 로 이중으로 걸러낸다.

Google News topic queries remain the backbone: stable, and the `when:Nd`
operator is what makes a weekly cadence possible.
"""

from __future__ import annotations

import os
import urllib.parse
from dataclasses import dataclass

GNEWS_BASE = "https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko"


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    url: str
    # "query" = Google News search, "feed" = direct publication RSS
    kind: str
    # higher = more likely to produce magazine-tone copy
    base_score: float = 0.0
    # weekly cap so one chatty feed cannot dominate the issue
    cap: int = 4


def _gn(q: str) -> str:
    return GNEWS_BASE.format(q=urllib.parse.quote(q))


# --------------------------------------------------------------------------
# 고정 축 — 교회와 세계(시선과 생각) / 영성과 삶의 두 축.
# 섹션 분류 자체는 tone.py 의 TOPICS 가 제목 키워드로 하므로, 여기서는
# "어떤 쿼리가 어떤 종류의 글을 낳는가"에만 관심이 있다.
# 뉴스성 쿼리는 7d, 영성·에세이처럼 늙지 않는 글은 14-30d.
# --------------------------------------------------------------------------
TOPIC_QUERIES: list[Source] = [
    # ── 교회 일반·뉴스성 (기사성이 강해 base를 낮게 잡는다) ────────────
    Source("gn_pope",      "교황",        _gn("교황 when:7d"),            "query", 0.2, 3),
    Source("gn_vatican",   "바티칸",      _gn("바티칸 when:7d"),          "query", 0.2, 3),
    Source("gn_catholic",  "가톨릭",      _gn("가톨릭 when:7d"),          "query", 0.3, 4),
    Source("gn_social",    "가톨릭 사회", _gn("가톨릭 사회 when:7d"),     "query", 0.3, 3),

    # ── 시선과 생각 — 칼럼·오피니언 계열 ─────────────────────────────
    Source("gn_column",    "가톨릭 칼럼", _gn("가톨릭 칼럼 when:14d"),    "query", 0.8, 3),

    # ── 영성과 삶 — 묵상·전례·신앙생활 계열 ──────────────────────────
    Source("gn_spirit",    "가톨릭 영성", _gn("가톨릭 영성 when:14d"),    "query", 0.7, 3),
    Source("gn_meditate",  "묵상",        _gn("가톨릭 묵상 when:14d"),    "query", 0.7, 3),
    Source("gn_lectio",    "렉시오 디비나", _gn("렉시오 디비나 when:14d"),"query", 0.8, 3),
    Source("gn_gospel",    "주일 복음",   _gn("주일 복음 묵상 when:7d"),  "query", 0.6, 3),
    Source("gn_liturgy",   "전례",        _gn("가톨릭 전례 when:14d"),    "query", 0.5, 3),
    Source("gn_pilgrim",   "성지 순례",   _gn("성지 순례 when:14d"),      "query", 0.6, 3),
    Source("gn_saint",     "성인",        _gn("가톨릭 성인 when:30d"),    "query", 0.5, 3),
    Source("gn_family",    "가정 신앙",   _gn("가톨릭 가정 when:14d"),    "query", 0.4, 3),
    Source("gn_youth",     "청년 신앙",   _gn("가톨릭 청년 when:14d"),    "query", 0.4, 3),
    Source("gn_essay",     "신앙 에세이", _gn("신앙 에세이 when:30d"),    "query", 0.9, 4),
]

# --------------------------------------------------------------------------
# Direct publication feeds — 비어 있다(2026-10-30 실측).
#
# 후보였던 매체들의 RSS를 모두 확인했으나 아래 DEAD_FEEDS 처럼 실패했다.
# 구독 피드를 발견하면 여기에 Source(...) 한 줄을 추가하면 되고, 그 전에는
# Google News 검색 쿼리가 수집을 전담한다. 비어 있는 리스트는 오류가 아니다.
# --------------------------------------------------------------------------
PUBLICATION_FEEDS: list[Source] = [
    # 예시 (검증 후 주석 해제):
    # Source("cpbc", "가톨릭평화신문", "https://검증된/rss.xml", "feed", 0.5, 3),
]


# --------------------------------------------------------------------------
# concept.txt — 이번 주 컨셉이 기사 수집으로 이어지는 지점.
#
# 형식 (저장소 루트, UTF-8):
#     바쁜 일상의 성실한 침묵      ← 첫 줄: 이번 주 테마 (기록용 + 서두 생성 기준)
#     검색: 디지털 침묵 기도        ← `검색:` 줄마다 Google News 검색 추가 (최대 6개)
#     검색: 렉시오 디비나
#     다음주: 주일 복음 미리 읽기   ← 선택. 메일 하단 '다음 주 예고'에 표시
#
# `#` 로 시작하는 줄은 주석. 파일이 없으면 고정 축만으로 수집한다.
# cover.txt 처럼 업데이트에 지워지지 않도록 `.life-cover` 가 우선한다.
# --------------------------------------------------------------------------
_CONCEPT_NAMES = (".life-concept", "concept.txt")


def _concept_paths() -> list[str]:
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(here)
    return [os.path.join(base, n) for base in (os.getcwd(), repo) for n in _CONCEPT_NAMES]


def load_concept() -> dict:
    """concept.txt 를 읽어 {'concept', 'queries', 'next_week', 'file'} 를 돌려준다.

    절대 raise 하지 않는다. `다음주:` / `다음 주:` 줄은 선택적이다.
    """
    for path in _concept_paths():
        try:
            with open(path, "r", encoding="utf-8") as fh:
                lines = [ln.strip() for ln in fh if ln.strip() and not ln.strip().startswith("#")]
        except OSError:
            continue
        if not lines:
            continue
        queries = [ln.split(":", 1)[1].strip() for ln in lines
                   if ln.startswith("검색") and ":" in ln]
        queries = [q for q in queries if q]
        next_week = next((ln.split(":", 1)[1].strip() for ln in lines
                          if (ln.startswith("다음주") or ln.startswith("다음 주")) and ":" in ln), "")
        concept = next((ln for ln in lines if not ln.startswith("검색")
                        and not ln.startswith("다음주") and not ln.startswith("다음 주")), "")
        if concept or queries:
            return {"concept": concept[:80], "queries": queries[:6],
                    "next_week": next_week[:60], "file": os.path.basename(path)}
    return {"concept": "", "queries": [], "next_week": "", "file": ""}


def _concept_sources() -> list[Source]:
    c = load_concept()
    out: list[Source] = []
    # 2026-11-13 개정 (LIFE & No. 46 실측 반영): 컨셉 기사가 톤 점수 경쟁에서
    # 밀리지 않게 base 0.5→1.2, 상한 3→5. 하드 블록은 그대로 적용된다.
    for i, q in enumerate(c["queries"], 1):
        out.append(Source(f"concept_{i}", f"컨셉·{q}", _gn(f"{q} when:7d"), "query", 1.2, 5))
    return out


ALL_SOURCES: list[Source] = TOPIC_QUERIES + PUBLICATION_FEEDS + _concept_sources()

# Probed and confirmed unusable — do not re-add without re-testing.
# (2026-10-30 실측. 가톨릭 매체 RSS 확정 시 이 아래로 옮기지 말고
#  PUBLICATION_FEEDS 에 새로 추가할 것.)
DEAD_FEEDS: dict[str, str] = {
    "https://www.vaticannews.va/ko.rss":                  "HTTP 404",
    "https://news.cpbc.co.kr/rss/allArticle.xml":         "HTTP 403 AccessDenied",
    "https://www.catholictimes.co.kr/rss/allArticle.xml": "HTTP 200 but 0 items",
    "https://www.catholictimes.co.kr/rss":                "HTTP 404",
}


def sources_for(keys: list[str] | None = None) -> list[Source]:
    """Return the source list, optionally narrowed to specific keys."""
    if not keys:
        return ALL_SOURCES
    wanted = {k.strip() for k in keys if k.strip()}
    picked = [s for s in ALL_SOURCES if s.key in wanted]
    return picked or ALL_SOURCES
