"""Feed sources for LIFE & Weekend Papers — 컨셉 우선 개정판 (2026-10-29).

파이프라인 원칙 (이번 개정으로 확정)
------------------------------------
1. 컨셉이 먼저다. 이번 주 컨셉과 검색어를 concept.txt 에 적으면 그 키워드로
   Google News 검색이 자동 추가된다. 파일이 없으면 아래 고정 축만으로 수집.
2. 피드는 기획 의도 세 축 — 생활건강 · 레저 · 생활 상식 — 에만 맞춘다.
   사진 확보를 위해 패션·업계 매체를 싣던 이전 방식은 폐지한다.
   표지 사진은 이제 사용자가 직접 만들어 `photo:` 로 지정하므로
   "피드에서 사진이 나올까"는 고민 자체가 사라진다.
3. 업체 소개 · 홍보성 · 행사 판매 기사는 tone.py 의 하드 차단과
   여기의 낮은 base_score 로 이중으로 걸러낸다.

Google News topic queries remain the backbone: stable, and the `when:Nd`
operator is what makes a weekly cadence possible. Direct publication feeds
are kept to four outlets that actually write reader-facing copy.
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
# 고정 축 — 기획 의도 3축 + (창간 의도인) 여행레저의 서정 계열.
# 쿼리별 `when:` 창은 기사 성격에 맞게 유지: 뉴스성 쿼리는 7d,
# 에세이·상식처럼 늙지 않는 글은 14-30d.
# --------------------------------------------------------------------------
TOPIC_QUERIES: list[Source] = [
    # ── 축 1: 생활건강 ──────────────────────────────────────────────────
    Source("gn_sleep",     "수면 습관",     _gn("수면 습관 when:7d"),            "query", 0.0, 3),
    Source("gn_burnout",   "번아웃",        _gn("번아웃 when:14d"),              "query", 0.4, 3),
    Source("gn_diet",      "식단 관리",     _gn("식단 관리 when:7d"),            "query", 0.0, 3),
    Source("gn_meditate",  "명상·마음챙김", _gn("명상 마음챙김 when:14d"),       "query", 0.6, 3),
    Source("gn_wellness",  "웰니스",        _gn("웰니스 when:14d"),              "query", 0.0, 3),
    Source("gn_htip",      "건강 상식",     _gn("건강 상식 when:14d"),           "query", 0.7, 4),

    # ── 축 2: 레저 ─────────────────────────────────────────────────────
    Source("gn_walk",      "걷기 습관",     _gn("걷기 습관 when:7d"),            "query", 0.4, 3),
    Source("gn_running",   "러닝",          _gn("러닝 when:7d"),                 "query", 0.0, 3),
    Source("gn_hiking",    "등산·트레킹",   _gn("등산 트레킹 when:7d"),          "query", 0.5, 3),
    Source("gn_bike",      "자전거 라이딩", _gn("자전거 라이딩 when:7d"),        "query", 0.5, 3),
    Source("gn_camping",   "캠핑",          _gn("캠핑 when:7d"),                 "query", 0.2, 3),

    # ── 축 3: 생활 상식 ────────────────────────────────────────────────
    Source("gn_lifetip",   "생활 상식",     _gn("생활 상식 when:14d"),           "query", 0.7, 4),
    Source("gn_clean",     "청소·정리",     _gn("청소 정리 노하우 when:14d"),    "query", 0.5, 3),
    Source("gn_foodtip",   "식품 보관",     _gn("음식 보관 유통기한 when:14d"),  "query", 0.5, 3),
    Source("gn_season",    "제철 음식",     _gn("제철 음식 when:14d"),           "query", 0.4, 3),

    # ── 여행레저 (창간 의도 축 — 업체·상품 보도가 섞이지 않는 계열만) ──
    Source("gn_weekend",   "주말여행",      _gn("주말여행 when:7d"),             "query", 0.6, 4),
    Source("gn_daytrip",   "당일치기 여행", _gn("당일치기 여행 when:7d"),        "query", 0.6, 4),
    Source("gn_train",     "기차여행",      _gn("기차 여행 when:14d"),           "query", 0.7, 3),
    Source("gn_island",    "섬여행",        _gn("섬 여행 when:14d"),             "query", 0.7, 3),
    Source("gn_travel_essay", "여행 에세이", _gn("여행 에세이 when:30d"),         "query", 0.9, 4),
]

# --------------------------------------------------------------------------
# Direct publication feeds — 4 곳만 남겼다.
#
# 개정 전에는 표지 사진 확보를 위해 마리끌레르(base 0.9)·우먼센스·식품음료신문·
# 트래블데일리·투어코리아·여행신문까지 싣는 바, 업계 보도·홍보성 기사가 후보군의
# 상당수를 차지했다. 표지는 사용자 지정 사진을 쓰므로, 이제 피드 선정 기준은
# 오직 "독자용 글을 쓰는가" 하나다.
# --------------------------------------------------------------------------
PUBLICATION_FEEDS: list[Source] = [
    Source("kormedi",    "코메디닷컴", "https://kormedi.com/feed/",                    "feed", 0.2, 3),
    Source("khealth",    "헬스경향",   "https://www.k-health.com/rss/allArticle.xml",  "feed", 0.3, 3),
    Source("seoul_life", "서울신문",   "https://www.seoul.co.kr/xml/rss/rss_life.xml", "feed", 0.0, 2),
    Source("hani_all",   "한겨레",     "https://www.hani.co.kr/rss/",                  "feed", 0.1, 2),
]


# --------------------------------------------------------------------------
# concept.txt — 이번 주 컨셉이 기사 수집으로 이어지는 지점.
#
# 형식 (저장소 루트, UTF-8):
#     가을 아침 산책          ← 첫 줄: 이번 주 컨셉 (기록용)
#     검색: 아침 산책 습관     ← `검색:` 줄마다 Google News 검색 추가 (최대 6개)
#     검색: 가을 산책 코스
#
# `#` 로 시작하는 줄은 주석. 파일이 없으면 고정 축만으로 수집한다.
# cover.txt 처럼 업데이트에 지워지지 않도록 `.life-concept` 가 우선한다.
# --------------------------------------------------------------------------
_CONCEPT_NAMES = (".life-concept", "concept.txt")


def _concept_paths() -> list[str]:
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(here)
    return [os.path.join(base, n) for base in (os.getcwd(), repo) for n in _CONCEPT_NAMES]


def load_concept() -> dict:
    """concept.txt 를 읽어 {'concept', 'queries', 'file'} 를 돌려준다. 절대 raise 하지 않는다."""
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
        concept = next((ln for ln in lines if not ln.startswith("검색")), "")
        if concept or queries:
            return {"concept": concept[:80], "queries": queries[:6],
                    "file": os.path.basename(path)}
    return {"concept": "", "queries": [], "file": ""}


def _concept_sources() -> list[Source]:
    c = load_concept()
    out: list[Source] = []
    for i, q in enumerate(c["queries"], 1):
        out.append(Source(f"concept_{i}", f"컨셉·{q}", _gn(f"{q} when:7d"), "query", 0.5, 3))
    return out


ALL_SOURCES: list[Source] = TOPIC_QUERIES + PUBLICATION_FEEDS + _concept_sources()

# Probed and confirmed unusable — do not re-add without re-testing.
DEAD_FEEDS: dict[str, str] = {
    "https://health.chosun.com/rss/health.xml":         "0 items",
    "https://www.hidoc.co.kr/rss/news":                 "0 items",
    "https://www.foodtoday.or.kr/rss/allArticle.xml":   "0 items",
    "https://lady.khan.co.kr/rss/rssdata/lady_news.xml":"0 items",
    "https://www.travel-leisure.co.kr/rss/allArticle.xml": "ConnectionError",
    "https://www.montly.co.kr/rss/allArticle.xml":      "ConnectionError",
    "https://www.camppingmagazine.co.kr/rss/allArticle.xml": "ConnectionError",
    "https://www.outdoornews.co.kr/rss/allArticle.xml": "SSLError",
    "https://brunch.co.kr/rss/":                        "HTTP 404",
    "https://www.hidoc.co.kr/rss/":                     "HTTP 404",
    "https://health.chosun.com/rss/health.xml":         "HTTP 404",
    "https://www.khan.co.kr/rss/rssdata/kh_life.xml":   "HTTP 404",
    "https://www.hankookilbo.com/rss/news":             "HTTP 404",
    "https://www.hani.co.kr/rss/section/00700000/":     "HTTP 404 (use hani_all)",
    "https://www.wikitree.co.kr/rss/":                  "HTTP 404",
    "https://www.travie.co.kr/rss/allArticle.xml":      "SSL CERTIFICATE_VERIFY_FAILED",
    "https://www.outdoornews.co.kr/rss/allArticle.xml": "SSL CERTIFICATE_VERIFY_FAILED",
    "https://www.esquirekorea.co.kr/rss/allArticle.xml":"returns 0 items",
}


def sources_for(keys: list[str] | None = None) -> list[Source]:
    """Return the source list, optionally narrowed to specific keys."""
    if not keys:
        return ALL_SOURCES
    wanted = {k.strip() for k in keys if k.strip()}
    picked = [s for s in ALL_SOURCES if s.key in wanted]
    return picked or ALL_SOURCES
