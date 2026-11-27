"""The magazine tone filter — the reason this is not a news aggregator.

A news collector's job is to include everything that matches. A magazine
editor's job is to *throw things away*. This module is the throwing-away.

Soli Deo edition (2026-10-30): LIFE & 시절의 여행·패션·스테이 규칙은 걷어내고
가톨릭 주간지에 맞는 가점 체계(신앙·영성·전례)와 세 섹션 토픽 지도
(바티칸 / 시선과 생각 / 영성과 삶)로 다시 세웠다. 남아 있는 차단·감점 규칙은
두 매거진이 공유하는 상식 — 판매·행사·모집·운세·연예는 어느 쪽이든
독자용 글이 아니라는 판단 — 이다. kept rule마다 근거가 된 예시를 남긴다.
규칙에서 예시를 지우면 다음 사람이 다듬다가 규칙이 죽는다.

Scoring
-------
    score = source.base_score + sum(bonus rules) - sum(penalty rules)
    score >= KEEP_THRESHOLD      -> keep
    HOLD_THRESHOLD <= score < KEEP -> hold  (usable if the issue is thin)
    score < HOLD_THRESHOLD       -> drop

Hard blocks set score to -99 regardless of anything else: a 성물 판매 공지는
아무리 좋은 키워드를 달고 있어도 주일의 읽을거리가 아니다.

`--explain` prints the reasons. Never remove that: when a filter drops
something good, the reasons are the only way to find out why.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

KEEP_THRESHOLD = 0.4
HOLD_THRESHOLD = -1.2


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: str
    weight: float
    # example headline that motivated the rule
    example: str = ""


# ---------------------------------------------------------------------------
# HARD BLOCKS — instant drop. These are categories, not matters of degree.
# ---------------------------------------------------------------------------
HARD_BLOCKS: list[Rule] = [
    # ── pharma / medical industry ──────────────────────────────────────
    # "유유테이진, 부산공무원노조와 '수면건강 케어' 업무협약"  (LIFE &에서 4건/주)
    Rule("pharma", r"제약|바이오|신약|임상|적응증|허가|식약처|처방|치료제|백신|항체|"
                   r"세마글루타이드|비만치료|당뇨|파킨슨|항암|의료기기|의료산업", -99,
         "대원제약, 먹는 세마글루타이드 개발"),
    # "유유테이진메디케어, 부산공무원노조와 '수면건강 케어' MOU"
    # 가톨릭 기관(병원·학교)의 협약 보도도 기관 업무 기록이지 묵상이 아니다.
    Rule("mou", r"MOU|업무협약|협약|협력\s*체결|양해각서|공동\s*연구", -99,
         "가톨릭대, 지자체와 스마트헬스케어 협약"),
    # hospital / clinic operations are not features
    Rule("hospital_ops", r"병원|의료원|의료센터|응급실|건강강좌|진료|개원|의료진|"
                          r"간호사|수련|전공의|보건소|건강검진", -99,
         "가톨릭대학교 서울성모병원, 간호사 00명 채용"),
    # ── corporate / market ────────────────────────────────────────────
    Rule("market", r"주가|테마주|상한가|급등|급락|코스피|코스닥|실적|영업이익|매출|"
                   r"투자|공모|상장|인수|합병|자회사|사업구조", -99,
         "부광약품, 신약개발·생산 자회사 전문화"),
    # 시상식·위촉·표창 보도 — 교회 기관 소식도 이 틀에 걸린다
    Rule("pr_agency", r"홍보대사|위촉|캠페인\s*실시|기념\s*행사|성료|개최|"
                       r"선정|수상|표창|공모전|이벤트\s*진행", -99,
         "가톨릭평화방송, 창립 기념 행사 개최"),
    # ── institutional PR / 기관·진흥 보도자료 ─────────────────────────
    # "전시 참가자 관광 연계로 대전 체류 시너지"   ← LIFE & No. 46 실측 사례
    #   ('체류'가 stay 가점을 받아 통과). 가톨릭 기관·진흥원 보도자료도 같은 틀.
    Rule("pr_org", r"진흥원|마이스|MICE|컨벤션|바이어|관광\s*연계|체류형|시너지|"
                   r"산업\s*진흥", -99,
         "전시 참가자 관광 연계로 대전 체류 시너지"),
    # ── product / promo press releases ────────────────────────────────
    # 성물·서적·콘텐츠 판매 안내 — "구매|가격|판매"가 들어가면 유통 소식이다
    Rule("promo", r"패키지\s*(출시|선보|판매|운영)|출시|런칭|리뉴얼|프로모션|"
                   r"할인|혜택|특가|이벤트|팝업|한정판|신제품|선보여|마련", -99,
         "가톨릭 출판사, 새 달력 판매 시작"),
    Rule("retail", r"브랜드\s*(론칭|공개)|매장\s*오픈|입점|판매량|구매|가격|판매|"
                    r"무료\s*제공|증정|경품", -99,
         "성물점, 묵주 판매 알림"),
    # ── hard news / disaster / crime / politics ───────────────────────
    # 주간지의 대상은 묵상·칼럼·영성 — 수사·사고·재판 보도는 범주에서 잘라낸다
    Rule("crime", r"경찰|검찰|법원|구속|기소|선고|무죄|유죄|징역|벌금|"
                   r"흉기|살인|강도|성폭력|마약|음주운전|사고\s*발생|숨져|사망|"
                   r"압수수색|수사", -99,
         "교회 관계자 횡동 혐의 기소"),
    Rule("disaster", r"태풍|호우|폭우|폭설|한파|폭염\s*경보|지진|산불|화재|"
                      r"감염병|확진|코로나|독감\s*유행|미세먼지\s*나쁨", -99,
         "태풍 북상, 주일 미사 영향은?"),
    Rule("politics", r"대통령|국회|여당|야당|장관|의원|시장\s*후보|선거|"
                      r"정부\s*발표|예타|고속도로\s*건설|예산", -99,
         "정부 발표, 종교인 과세 방침"),
    # ── entertainment / sports ────────────────────────────────────────
    Rule("ent", r"예능|드라마|아이돌|연예|열애|결혼|이혼|별세|사망설|"
                 r"뮤직비디오|컴백|활동\s*중단|논란|고백\s*인터뷰|유튜버|인플루언서", -99,
         "'나 혼자 산다' 유리, 제주 슬로우라이프 공개"),
    Rule("game_sports", r"RPG|게임|출시일|얼리\s*액세스|프로야구|축구|배구|"
                         r"야구|올림픽|월드컵|선수단|감독\s*선임", -99,
         "슬로우라이프 RPG '문프로스트'"),
    # ── publishing / listing notices, not editorial writing ────────────
    # "최창규 대동서적 대표, 에세이 '길은 나를 비우고 다시 채웠다' 발간"
    # '에세이' 키워드로 가점받고 들어오는 발간 안내를 막는다. 서평은 살린다.
    Rule("publishing", r"출간|발간|펴냈|펴내|신간|단행본|저서|저자\s*강연|북토크|북콘서트", -99,
         "새 책 '기도의 조건' 출간 알림"),
    Rule("bestseller", r"베스트셀러|스테디셀러|판매\s*순위|주간\s*베스트", -99,
         "[베스트셀러] 영성 서적 2위로 껑충"),
    # ── promo dressed as a feature ─────────────────────────────────────
    # "풍요로운 가을! 애플TV와 함께 세계 미식 여행 어떠세요"  ← 순수 광고
    Rule("ad_voice", r"어떠세요|어때요|만나보세요|즐겨보세요|확인하세요|둘러보세요|"
                      r"소개합니다|전해드립니다|알려드립니다|추천드립니다|준비했습니다|"
                      r"함께\s*하세요|신청하세요|예약하세요", -99,
         "가톨릭 앱과 함께 신앙생활 어떠세요"),
    # ── off-beat subjects ────────────────────────────────────────────
    Rule("offbeat_subject", r"보험|컨설턴트|블루리본|밴드|음반|앨범|기자간담|포럼\s*발표|"
                            r"협동조합|프랜차이즈|가맹|창업|부동산|청약|분양|"
                            r"손보|생보|생명보험|화재보험|카드사|증권사|은행\s*본점", -99,
         "[르포] 여심 잡는 손해보험 사옥"),
    # ── civic / institutional notices ─────────────────────────────────
    # "상주시, '슬로라이프 페스티벌' 개최...24~25일" — 교구·단체 공지도 같은 틀
    Rule("civic", r"[가-힣]{0,12}(주민자치회|지원센터|네트웍스|네트워크|관광공사|교육청)\s*,|"
                   r"^\s*[가-힣]{1,6}(\s+[가-힣]{1,6})?(시|군|구|도)\s*,|"
                   r"운영\s*(시작|확대)|조성\s*완료|준공|정비\s*사업|"
                   r"위원회|공사|공단|재단|협회|조합", -99,
         "○○교구, 사회복지재단 이사회 결과"),
    # 후원·성금 모집 — 나눔의 실천을 다룬 글은 살리고, 모집 공고는 막는다
    Rule("donation", r"기부\s*안내|성금|후원\s*금|모금\s*안내|수익금", -99,
         "○○교구, 성금 모금 안내"),
    # 운세 / horoscope columns
    Rule("horoscope", r"운세|사주|타로|띠별", -99, "[김동완의 오늘의 운세]"),
    # 모집·공고 — 봉사자 모집, 신도 모집, 채용 공고는 전부 기관 공지다
    Rule("recruit", r"모집|공고", -99,
         "○○교구, 청년 봉사단 모집"),
]


# ---------------------------------------------------------------------------
# PENALTIES — soft. Things that are usually not magazine copy but might be.
# ---------------------------------------------------------------------------
PENALTIES: list[Rule] = [
    Rule("pr_event", r"시상식|최우수상|우수상|장려상|감사패|상패|위촉식|감사장|MOU|업무협약|협약식|참관단|워크숍|간담회|공유회", -1.6, "유한킴벌리, 지속가능 경영의 실천과 소통"),
    Rule("pr_corp", r"지속가능\s*경영|ESG\s*경영|윤리경영|고객감동|고객만족|기업의\s*사회적|신제품\s*출시|브랜드\s*캠페인", -1.6, "기업의 사회적 가치 실천에 나섰다"),
    Rule("pr_release", r"방안을?\s*공유|방안을?\s*모색|나서기로|일환으로", -1.6, "분석 방안 공유회를 개최했다"),
    # Clickbait: a quoted question, or trailing ellipsis followed by a reveal.
    Rule("clickbait_q", r"[?？]\s*$", -0.7, "하느님은 왜 이런 일을 허락하실까?"),
    Rule("ellipsis", r"…|\.\.\.", -0.35, "무턱대고 기도하면 답이 온다…전문가가"),
    # superlatives and hype numbers
    Rule("hype_number", r"\d+\s*(배|위|년\s*연속|만\s*명|억\s*뷰)|\d+kg|"
                         r"-?\d+\s*kg\s*감량|완치|기적|충격|경악", -0.9,
         "믿음만으로 3일 만에 기적"),
    # very long headline = likely a straight news lede, not a feature title
    Rule("long_title", r"^.{62,}$", -0.5, ""),
    # listicle-thin: "3선" "top5" with no angle
    Rule("listicle", r"^\s*(top\s*\d|\d+선|베스트\s*\d+)", -0.4, ""),
    # industry/trade analysis rather than reader-facing
    Rule("industry", r"산업\s*동향|동향\s*분석|시장\s*규모|전망|정책|제도\s*개선|"
                      r"업계|통계|실태\s*조사|포럼|세미나|학회|ESG|경영칼럼|"
                      r"산업\s*읽기|연재\s*⑤|\[\d+\]\s*\w+의\s*\w+\s*읽기", -1.0,
         "[미디어 산업 읽기] ⑤ 종교 매체의 생존 전략"),
    # "가을 성지 걷기 코스 추천"  ← 불릿 목록형 추천글, 실질 내용 없음
    # -1.2→-1.6 (2026-11-13): '순례길'+place 가점이 겹치면 -1.2로는 상쇄된다.
    # 일반 소스(base≤0.3)에선 keep 불가(상한 0.05), 컨셉 검색(base 1.2)으로
    # 들어온 컨셉 관련 목록글만 예외적으로 살린다 — 컨셉 반영이 우선.
    Rule("bare_recommend", r"추천$|추천\s*\d|모음|리스트|베스트\s*\d|\d+선\s*추천", -1.6,
         "가을 성지 순례 코스 추천"),
    # multi-story bundles
    Rule("roundup", r"\[종합\]|\[모음\]|주간\s*(동향|브리핑)|한눈에\s*보는", -0.6, ""),
    # 강연·행사 안내. 장소와 키워드가 가점을 받고 실제로는 참가 모집인 경우가 많다
    Rule("event_notice", r"제\s*\d+\s*회|기행사|걷기행사|함께\s*걷는|같이\s*걷는|참가자|접수\s*중|선착순|"
                          r"축제|페스티벌|행사\s*개최|코스\s*운영|프로그램\s*운영", -1.4,
         "2026 와비 순례길 걷기 행사 24일"),
    # 보험·금융·업계 인터뷰. '인터뷰' 가점을 상쇄하고 더 떨어뜨린다.
    Rule("trade_interview", r"인터뷰.*(보험|증권|은행|계약|영업|컨설턴트|대표\s*취임)|"
                              r"(보험|증권|은행|컨설턴트)\s*인터뷰", -2.0,
         "[블루리본 컨설턴트 인터뷰-최연소 남자]"),
]


# ---------------------------------------------------------------------------
# BONUSES — the things we actually want.
# ---------------------------------------------------------------------------
BONUSES: list[Rule] = [
    # editorial genres — the magazine form itself
    Rule("genre_feature", r"\[르포\]|르포|에세이|산문|단상|\[포토\s*에세이\]", 0.7,
         "[영성 에세이] 감실 앞에서"),
    Rule("genre_planning", r"\[기획\]|기획\s*기사|\[특집\]", 1.0,
         "[특집] 사목 주보로 읽는 이웃의 얼굴"),
    # 가톨릭 매체의 인물 인터뷰는 사목·간증의 기록이라 가점한다
    Rule("genre_interview", r"인터뷰", 0.5,
         "[인터뷰] 지역 사목담당 신부님"),
    Rule("genre_column", r"에세이|수필|칼럼|산문|단상|연재", 0.35,
         "주현경 칼럼 — 주방에서의 영성"),
    # ── faith core — 가톨릭 주간지의 본체 ──────────────────────────────
    Rule("faith_core", r"가톨릭|천주교|교황|바티칸|주교|사제|수도회|수도자|본당|교구|성당", 0.9,
         "본당을 다시 세는 일 — 사목자의 기록"),
    Rule("spirit_practice", r"묵상|기도|영성|렉시오|성서|성경|복음|시편|전례|미사|성사|"
                             r"묵주|성무일과|감실|십자가의\s*길", 0.9,
         "렉시오 디비나, 말씀의 자리에 앉는 법"),
    Rule("witness", r"체험담|간증|회개|은혜|부르심|섬김|자선|덕행|성화|나눔의\s*삶", 0.5,
         "이웃의 얼굴로 오신 하느님 — 간증"),
    Rule("liturgical_season", r"대림|사순|부활|성탄|주일|축일|전례력|순교|현양|"
                               r"성모\s*월|묵주\s*월|대축일", 0.5,
         "대림 첫 주일, 기다림의 문"),
    Rule("sacred_place", r"성지|순례길|순례지|대성당|공소|와비", 0.5,
         "와비 순례길, 발길이 느려지는 곳"),
    # practical, do-able faith guidance
    Rule("practice", r"습관|루틴|방법|실천|아침|저녁|하루|10분|매일|"
                      r"지키는|바꾸는|시작하는|줄이는", 0.5,
         "하루 10분, 성무일과로 하루를 여닫는 습관"),
    # concrete place / season — specificity is what makes a feature readable
    Rule("place", r"[가-힣]{2,8}(도|시|군|읍|면|리|산|강|섬|숲|길|골목|마을|"
                   r"정원|해변|항구|역)", 0.4,
         "나주의 시골 공소에서"),
    Rule("season", r"가을|초겨울|봄날|여름밤|단풍|벚꽃|눈\s*내린|새벽|해질녘|"
                    r"황금빛|겨울\s*아침", 0.35,
         "대림의 새벽, 감실의 촛불"),
    # slowness — the magazine's whole thesis (침묵 추가: 창간 테마의 중심어)
    Rule("slow", r"느리|천천히|멈추|쉬어|비우|고요|조용|침묵|한가|여유|온전히|"
                  r"아무것도\s*하지|아무것도\s*안", 0.6,
         "'빨리'보다 '천천히'"),
    # human subject
    Rule("human", r"사람|이야기|목소리|얼굴|손|동행|함께|가족|노년|청년|"
                   r"작가|사진가|장인|주민|부부|어린이", 0.3, ""),
]


# ---------------------------------------------------------------------------
# topic classification — drives the three-section layout of the email
# ---------------------------------------------------------------------------
TOPICS: list[tuple[str, str, str]] = [
    # (key, label, keyword pattern)
    # ORDER MATTERS — first match wins. Specific before generic.
    ("vatican", "바티칸",
     r"교황|바티칸|교황청|성좌|콘클라베|시노드|주교회의"),
    ("society", "시선과 생각",
     r"사회|정의|평화|인권|생명|환경|기후|노동|경제|정치|교육|학교|대학|"
     r"역사|문화|예술|영화|음악|책|출판|언론|과학|의료|윤리|성명|경축|"
     r"메시지|칼럼|오피니언|다큐"),
    ("spirit", "영성과 삶",
     r"영성|묵상|기도|전례|미사|복음|성서|성경|성인|성모|마리아|요한|요셉|"
     r"렉시오|신앙|은총|성사|고해|영성체|성지|순례|신심|가정|일상|아침|저녁|"
     r"침묵|청년|어린이|신자|성직자|사제|수도|시편|주일|성무|믿음|사랑|희망|"
     r"삶|가족|부부"),
]


def classify_topic(title: str, summary: str = "") -> str:
    """Return the first matching topic key, or 'etc'.

    First-match (priority order), NOT highest-hit-count. Hit counting put
    '로마에 있는 한국 성당' stories into the wrong bucket because the article
    mentioned 여행; priority order fixes that class of error.
    """
    hay = f"{title} {summary}"
    for key, _label, pattern in TOPICS:
        if re.search(pattern, hay):
            return key
    return "etc"


def topic_label(key: str) -> str:
    for k, label, _ in TOPICS:
        if k == key:
            return label
    return "그 밖에"


# ---------------------------------------------------------------------------
# the filter itself
# ---------------------------------------------------------------------------

_COMPILED_BLOCKS = [(r, re.compile(r.pattern, re.I)) for r in HARD_BLOCKS]
_COMPILED_PEN = [(r, re.compile(r.pattern, re.I)) for r in PENALTIES]
_COMPILED_BON = [(r, re.compile(r.pattern, re.I)) for r in BONUSES]


def score_article(title: str, base_score: float = 0.0) -> tuple[float, str, list[str]]:
    """Score a headline. Returns (score, verdict, reasons).

    Hard blocks short-circuit: the first matching block returns immediately with
    -99, because category is not a matter of degree. A 성물 판매 공지 with lovely
    spirituality keywords is still a 판매 공지.
    """
    # 1. hard blocks — first match wins, no accumulation needed
    for rule, rx in _COMPILED_BLOCKS:
        if rx.search(title):
            return -99.0, "drop", [f"차단:{rule.name}"]

    # 2. soft penalties (weights are negative)
    score = float(base_score)
    reasons: list[str] = []
    for rule, rx in _COMPILED_PEN:
        if rx.search(title):
            score += rule.weight
            reasons.append(f"감점:{rule.name}")

    # 3. bonuses (weights are positive)
    for rule, rx in _COMPILED_BON:
        if rx.search(title):
            score += rule.weight
            reasons.append(f"가점:{rule.name}")

    if score >= KEEP_THRESHOLD:
        verdict = "keep"
    elif score >= HOLD_THRESHOLD:
        verdict = "hold"
    else:
        verdict = "drop"
        if not reasons:
            reasons.append("점수미달")

    return score, verdict, reasons


def tidy_headline(text: str) -> str:
    """Normalise a headline for display.

    Google News headlines routinely begin with a comma or a stray quote after the
    source suffix and desk prefix are stripped:

        , 사과 맛 대추에 요리 영감 '번쩍'…     <- leading comma
        '월출산 기(氣)' 품은 6가지 맛,…        <- unbalanced quote after truncation

    A leading comma or colon is always wrong, so drop it. A single leading quote
    is dropped too — if it were a real quote pair the closing mark would survive
    truncation somewhere in the string, and we check for that.
    """
    t = (text or "").strip()
    t = re.sub(r"^[,，、:;·\-—\s]+", "", t)
    for q in ("'", '"', "‘", "“"):
        if t.startswith(q):
            close = {"'": "'", '"': '"', "‘": "’", "“": "”"}[q]
            if t.count(q) + t.count(close) < 2:
                t = t[1:].lstrip()
            break
    return t.strip()


def apply_tone_filter(articles: list, keep_hold: bool = True) -> tuple[list, list]:
    """Mutate articles in place with tone fields. Returns (kept, dropped)."""
    kept, dropped = [], []
    for a in articles:
        score, verdict, reasons = score_article(a.title, a.base_score)
        a.tone_score = score
        a.tone_verdict = verdict
        a.tone_reasons = reasons
        a.title = tidy_headline(a.title)
        a.topic = classify_topic(a.title, a.summary_raw)
        if verdict == "keep" or (keep_hold and verdict == "hold"):
            kept.append(a)
        else:
            dropped.append(a)
    return kept, dropped


def explain(articles: list) -> str:
    """Human-readable dump of every drop decision, for tuning."""
    lines = []
    for a in articles:
        if a.tone_verdict == "drop":
            lines.append(f"[{a.tone_score:+.2f}] {a.title[:70]}")
            lines.append(f"          {', '.join(a.tone_reasons)}  ({a.source_name})")
    return "\n".join(lines)
