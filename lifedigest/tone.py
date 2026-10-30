"""The magazine tone filter — the reason this is not a news aggregator.

A news collector's job is to include everything that matches. A magazine
editor's job is to *throw things away*. This module is the throwing-away.

Every rule below was derived from real headlines sampled live from the
configured feeds, not invented. The comments quote the actual headline that
motivated each pattern, because a rule without its example gets "cleaned up"
by the next person and stops working.

Scoring
-------
    score = source.base_score + sum(bonus rules) - sum(penalty rules)
    score >= KEEP_THRESHOLD      -> keep
    HOLD_THRESHOLD <= score < KEEP -> hold  (usable if the issue is thin)
    score < HOLD_THRESHOLD       -> drop

Hard blocks set score to -99 regardless of anything else: a pharmaceutical
MOU is never a weekend magazine story, however many nice keywords it has.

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
    # "유유테이진, 부산공무원노조와 '수면건강 케어' 업무협약"  (x4 in one week)
    Rule("pharma", r"제약|바이오|신약|임상|적응증|허가|식약처|처방|치료제|백신|항체|"
                   r"세마글루타이드|비만치료|당뇨|파킨슨|항암", -99,
         "대원제약, 먹는 세마글루타이드 개발"),
    # "유유테이진메디케어, 부산공무원노조와 '수면건강 케어' MOU"
    Rule("mou", r"MOU|업무협약|협약|협력\s*체결|양해각서|공동\s*연구", -99,
         "유유테이진, 부산공무원노조와 수면건강 관리 협력"),
    # hospital / clinic operations are not lifestyle features
    Rule("hospital_ops", r"병원|의료원|의료센터|응급실|건강강좌|진료|개원|의료진|"
                          r"간호사|수련|전공의|보건소", -99,
         "원자력병원, 수면무호흡증 원인·진단·치료 건강강좌"),

    # ── corporate / market ────────────────────────────────────────────
    # "오세훈 무죄 선고에 주가 30% 폭등…상한가 찍은 '오세훈 테마주'는?"
    Rule("market", r"주가|테마주|상한가|급등|급락|코스피|코스닥|실적|영업이익|매출|"
                   r"투자|공모|상장|인수|합병|자회사|사업구조", -99,
         "부광약품, 신약개발·생산 자회사 전문화"),
    # "대만관광청이 배우 김혜윤을 한국 시장 홍보대사로 위촉"
    Rule("pr_agency", r"홍보대사|위촉|캠페인\s*실시|기념\s*행사|성료|개최|"
                       r"선정|수상|표창|공모전|이벤트\s*진행", -99,
         "[수상 그 후] 2025 대구광역시 건축상 우수상"),

    # ── product / promo press releases ────────────────────────────────
    # "코트야드 메리어트 서울 타임스퀘어, 겨울 호캉스 패키지 출시"
    Rule("promo", r"패키지\s*(출시|선보|판매|운영)|출시|런칭|리뉴얼|프로모션|"
                   r"할인|혜택|특가|이벤트|팝업|한정판|신제품|선보여|마련", -99,
         "그랜드 하얏트 서울, 가을 호캉스 혜택 마련"),
    # "슬로우 라이프웨어 '여여' 북촌서 첫 팝업 열어"
    Rule("retail", r"브랜드\s*(론칭|공개)|매장\s*오픈|입점|판매량|구매|가격|"
                    r"무료\s*제공|증정|경품|오픈\s*기념|개업|그랜드\s*오픈", -99,
         
         "슬로우 라이프웨어 '여여' 북촌서 첫 팝업 열어"),

    # ── hard news / disaster / crime / politics ───────────────────────
    # "인천 흉기난동범 최충락의 범행 이유"
    Rule("crime", r"경찰|검찰|법원|구속|기소|선고|무죄|유죄|징역|벌금|"
                   r"흉기|살인|강도|성폭력|마약|음주운전|사고\s*발생|숨져|사망|"
                   r"압수수색|수사", -99,
         "인천 흉기난동범 최충락의 범행 이유"),
    # "'주말 제주 여행 어쩌나'…태풍 '참피' 북상, 비행기 뜰 수 있을까?"
    Rule("disaster", r"태풍|호우|폭우|폭설|한파|폭염\s*경보|지진|산불|화재|"
                      r"감염병|확진|코로나|독감\s*유행|미세먼지\s*나쁨", -99,
         "태풍 '참피' 북상, 비행기 뜰 수 있을까?"),
    # "주말 90분 지옥길 뚫린다… 포천~철원 고속도로 예타 속도전"
    Rule("politics", r"대통령|국회|여당|야당|장관|의원|시장\s*후보|선거|"
                      r"정부\s*발표|예타|고속도로\s*건설|예산", -99,
         "포천~철원 고속도로 예타 속도전"),

    # ── entertainment / sports / obituary ─────────────────────────────
    # "'나 혼자 산다' 유리, 제주 슬로우라이프 공개→곱등이 등장에 '혼비백산'"
    Rule("ent", r"예능|드라마|아이돌|연예|열애|결혼|이혼|별세|사망설|"
                 r"뮤직비디오|컴백|활동\s*중단|논란|고백|유튜버|인플루언서", -99,
         "'나 혼자 산다' 유리, 제주 슬로우라이프 공개"),
    # "슬로우라이프 RPG '문프로스트'로, 상처 입은 마을을 재건"
    Rule("game_sports", r"RPG|게임|출시일|얼리\s*액세스|프로야구|축구|배구|"
                         r"야구|올림픽|월드컵|선수단|감독\s*선임", -99,
         "슬로우라이프 RPG '문프로스트'"),
    # "“배우가 쏜 화살, 관객 4명 스쳤다” 아찔한 사고"
    Rule("incident", r"공연\s*중\s*사고|무대\s*사고|관객|제작사|공식\s*입장|"
                      r"소속사|팬덤", -99, "뮤지컬 '연의 편지' 제작사 사과"),

    # ── publishing / listing notices, not editorial writing ────────────
    # "최창규 대동서적 대표, 에세이 '길은 나를 비우고 다시 채웠다' 발간"
    # "정찬수 서울시삼보연맹 회장, 돌로미티 우정 여행기 출간"
    # 이들은 '여행 에세이' 키워드 때문에 가점을 받았지만 실제로는 발간 안내다.
    Rule("publishing", r"출간|발간|펴냈|펴내|신간|단행본|저서|저자\s*강연|북토크|북콘서트", -99,
         "최창규 대동서적 대표, 에세이 '길은 나를 비우고 다시 채웠다' 발간"),
    # "[베스트셀러]노벨상 수상 앤 카슨 '빨강의 자서전' 2위로 껑충"
    Rule("bestseller", r"베스트셀러|스테디셀러|판매\s*순위|주간\s*베스트", -99,
         "[베스트셀러] 앤 카슨 '빨강의 자서전' 2위"),

    # ── promo dressed as a feature ─────────────────────────────────────
    # "그랜드 하얏트 서울, 남산 산책부터 미식까지 하루에 담는 가을 스테이케이션"
    # 호텔 chains are almost never editorial; the '산책' keyword pulls them through.
    Rule("chain_hotel", r"하얏트|힐튼|메리어트|쉐라톤|인터컨티넨탈|롯데호텔|신라호텔|조선호텔|노보텔", -99,
         "그랜드 하얏트 서울, 남산 산책부터 미식까지"),
    Rule("lookbook", r"신상\s*(스폿|매장)|오픈\s*소식|핫플레이스|쇼핑\s*리스트|에디터\s*픽", -99,
         "도쿄 나이키스킴스부터 상하이 아워레거시까지 신상 스폿 4"),

    # \"풍요로운 가을! 애플TV와 함께 세계 미식 여행 어떠세요\"  ← 순수 광고
    Rule("ad_voice", r"어떠세요|어때요|만나보세요|즐겨보세요|확인하세요|둘러보세요|"
                      r"소개합니다|전해드립니다|알려드립니다|추천드립니다|준비했습니다|"
                      r"함께\s*하세요|신청하세요|예약하세요", -99,
         "애플TV와 함께 세계 미식 여행 어떠세요"),
    # "대구에서도 직항으로 쿤밍 골프 여행 떠난다"  <- 여행 상품 기사
    Rule("travel_product", r"골프|라운딩|카지노|면세점|쇼핑\s*관광|단체\s*관광|"
                            r"관광\s*상품|여행\s*상품|크루즈\s*상품|특가|얼리버드|"
                            r"직항으로|취항|노선\s*신설", -99,
         "대구에서도 직항으로 쿤밍 골프 여행 떠난다"),
    # \"업가을, 든든한 전투복이 되어줄 재킷\"  ← 패션 화보。 LIFE & 범위밖
    Rule("fashion", r"재킷|아우터|트렌치|패션|스타일링|코디|트렌드\s*룩|컬렉션|"
                     r"런웨이|화보|슈즈|가방|액세서리|트레이닝복|맨투맨|후드|코듀로이|"
                     r"니트|스웨터|코트|셔츠|원피스|데님|청바지|슬랙스|와이드팬츠|"
                     r"울\s*원단|울\s*소재|캐시미어|리넨|가먼트|컬래버|"
                     r"질\s*샌더|푸마|나이키|아디다스|무신사", -99,
         "울 원단으로 지은 트레이닝복 (질 샌더 x 푸마)"),
    # \"노벨 문학상 캐나다 시인·에세이작가 앤 카슨\"  ← 문학 뉴스
    Rule("literary_news", r"노벨\s*문학상|북클럽|작가\s*선정|문학상|수상작|시인|소설가", -99,
         "노벨 문학상 캐나다 시인·에세이작가 앤 카슨"),

    # ── off-beat subjects ────────────────────────────────────────────
    # "[TEN인터뷰] 터치드, 6년 만에 꺼낸 '극야'"      ← 밴드 인터뷰
    # "[블루리본 컨설턴트 인터뷰-최연소 남자] 초심은..."  ← 업계 인터뷰
    # 둘 다 '인터뷰' 키워드로 가점을 받았지만 LIFE &의 대상이 아니다.
    Rule("offbeat_subject", r"보험|컨설턴트|블루리본|밴드|음반|앨범|기자간담|포럼\s*발표|"
                            r"협동조합|프랜차이즈|가맹|창업|부동산|청약|분양|"
                            r"손보|생보|생명보험|화재보험|카드사|증권사|은행\s*본점", -99,
         "[르포]여심 잡는 한화손보 한남사옥…색다른 웰니스"),

    # ── civic / institutional notices ─────────────────────────────────
    # "상주시, '슬로라이프 페스티벌' 개최...24~25일"
    Rule("civic", r"^\s*[가-힣]{2,6}(시|군|구|도)\s*,|"
                   r"운영\s*(시작|확대)|조성\s*완료|준공|정비\s*사업|"
                   r"위원회|공사|공단|재단|협회|조합", -99,
         "상주시, '슬로라이프 페스티벌' 개최"),
    # "슬로우라이프·웰니스 아브 Ab, 프리마켓 수익금 100만원 진명복지재단에 기부"
    Rule("donation", r"기부|후원|나눔\s*행사|봉사|성금|수익금", -99,
         "프리마켓 수익금 100만원 진명복지재단에 기부"),
    # 운세 / horoscope columns
    Rule("horoscope", r"운세|사주|타로|띠별", -99, "[김동완의 오늘의 운세]"),
]


# ---------------------------------------------------------------------------
# PENALTIES — soft. Things that are usually not magazine copy but might be.
# ---------------------------------------------------------------------------
PENALTIES: list[Rule] = [
    # Clickbait: a quoted question, or trailing ellipsis followed by a reveal.
    # "“회·해산물만 있는 줄 알았는데, 한우 맛은 어떨까?”"
    Rule("clickbait_q", r"[?？]\s*$", -0.7, "한우 맛은 어떨까?"),
    Rule("ellipsis", r"…|\.\.\.", -0.35, "무턱대고 뛰면 관절염 온다…전문의가"),
    # superlatives and hype numbers
    Rule("hype_number", r"\d+\s*(배|위|년\s*연속|만\s*명|억\s*뷰)|\d+kg|"
                         r"-?\d+\s*kg\s*감량|완치|기적|충격|경악", -0.9,
         "3일 만에 -5kg"),
    # very long headline = likely a straight news lede, not a feature title
    Rule("long_title", r"^.{62,}$", -0.5, ""),
    # listicle-thin: "3선" "top5" with no angle
    Rule("listicle", r"^\s*(top\s*\d|\d+선|베스트\s*\d+)", -0.4, ""),
    # "도쿄 나이키스킴스부터 상하이 아워레거시까지 신상 스폿 4"
    Rule("travel_clickbait", r"부터\s*[가-힣]+까지|총정리|한\s*번에\s*보는|모아\s*보는", -0.8,
         "도쿄 …부터 상하이 …까지 신상 스폿"),
    # industry/trade analysis rather than reader-facing
    Rule("industry", r"산업\s*동향|동향\s*분석|시장\s*규모|전망|정책|제도\s*개선|"
                      r"업계|통계|실태\s*조사|포럼|세미나|학회|ESG|경영칼럼|"
                      r"산업\s*읽기|연재\s*⑤|\[\d+\]\s*\w+의\s*\w+\s*읽기", -1.0,
         "[문상윤의 미식관광 산업 읽기] ⑤ 요즘 맛집은 앱이 정한다"),
    # "가을 단풍 걷기 서울둘레길 추천"  ← 불릿 목록형 추천글, 실질 내용 없음
    Rule("bare_recommend", r"추천$|추천\s*\d|모음|리스트|베스트\s*\d|\d+선\s*추천", -1.2,
         "가을 단풍 걷기 서울둘레길 추천"),
    # multi-story bundles
    Rule("roundup", r"\[종합\]|\[모음\]|주간\s*(동향|브리핑)|한눈에\s*보는", -0.6, ""),
]


# ---------------------------------------------------------------------------
# BONUSES — the things we actually want.
# ---------------------------------------------------------------------------
BONUSES: list[Rule] = [
    # editorial genres — the magazine form itself
    # '르포'는 양면적이다. 진짜 현장 취재도 있지만 기업 홍보용 현장 르포가 많아
    # 무조건 높은 점수를 주면 사옥 투어·공장 견학이 이슈에 들어온다.
    Rule("genre_feature", r"\[르포\]|르포|에세이|산문|단상|\[포토\s*에세이\]", 0.7,
         "[감성에세이] 가을볕 내린 언덕 끝"),
    Rule("genre_planning", r"\[기획\]|기획\s*기사|\[N차\s*여행\]|\[주말\s*\w+\]", 1.0,
         "[N차 여행] 강바람 따라 걷고 녹지를 잇다"),
    # '인터뷰'는 양날의 칼이다. 매거진 인터뷰도 있지만 연예·업계 인터뷰가 훨씬 많다.
    Rule("genre_interview", r"인터뷰", 0.35,
         "[TEN인터뷰] 터치드, 6년 만에 꺼낸 '극야'"),
    # 해외 에세이·칼럼도 있다. 다만 '에세이' 단어만으로 가점을 주면 책·작가 뉴스가
    # 통과하므로, 글쓰기 장르와 여행·장소 키워드가 동시에 있을 때만 인정한다.
    Rule("genre_essay_travel", r"(여행기|기행|답사|순례|산책길|걷기|떠난|머문|체류)", 0.8,
         "도쿠시마 2박 3일 여행기"),
    Rule("genre_column", r"에세이|수필|칼럼|산문|단상|연재", 0.35,
         "유쌤의 행복에세이 — 동네 목욕탕"),
    # practical, do-able lifestyle guidance
    Rule("practice", r"습관|루틴|방법|실천|아침|저녁|하루|10분|매일|"
                      r"지키는|바꾸는|시작하는|줄이는", 0.5,
         "부상 없는 러닝 습관"),
    # concrete place / season — specificity is what makes a feature readable
    Rule("place", r"[가-힣]{2,8}(도|시|군|읍|면|리|산|강|섬|숲|길|골목|마을|"
                   r"정원|해변|항구|역)", 0.4,
         "나주 영산강정원에 펼쳐진 미식여행"),
    Rule("season", r"가을|초겨울|봄날|여름밤|단풍|벚꽃|눈\s*내린|새벽|해질녘|"
                    r"황금빛|겨울\s*아침", 0.35,
         "이 황금빛 숲길, 다음 주말이 마지막이에요"),
    # slowness — the magazine's whole thesis
    Rule("slow", r"느리|천천히|멈추|쉬어|비우|고요|조용|한가|여유|온전히|"
                  r"아무것도\s*하지|아무것도\s*안", 0.6,
         "'빨리'보다 '천천히'"),
    # "[감성에세이] 가을볕 내린 언덕 끝, 81년의 숨결이 머무는 집… 부여 '수북로1945'"
    Rule("genre_essay_col", r"\[감성\s*에세이\]|\[수필\]|\[생활\s*에세이\]", 1.2,
         "[감성에세이] 가을볕 내린 언덕 끝, 81년의 숨결이 머무는 집"),
    # 강연·행사뉴스。 장소와 키워드가 가점을 받고 실제로는 참가 안내인 경우가 많다
    Rule("event_notice", r"기행사|걷기행사|함께\s*걷는|같이\s*걷는|참가자\s*모집|접수\s*중|선착순|"
                          r"축제|페스티벌|행사\s*개최|코스\s*운영|프로그램\s*운영", -1.4,
         "2026 성안올레 걷기 축제 24일 3코스"),
    # 보험·금융·업계 인터뷰. '인터뷰' 가점을 상쇄하고 더 떨어뜨린다.
    Rule("trade_interview", r"인터뷰.*(보험|증권|은행|계약|영업|컨설턴트|대표\s*취임)|"
                              r"(보험|증권|은행|컨설턴트)\s*인터뷰", -2.0,
         "[블루리본 컨설턴트 인터뷰-최연소 남자]"),
    # 리스트·큐레이션 글은 실질 내용이 없을 때가 많다
    Rule("listicle_spot", r"스폿\s*\d|신상\s*\d|호텔\s*\d|스테이\s*\d|\d+곳|\d+선", -0.7,
         "신상 스폿 4"),
    # human subject
    Rule("human", r"사람|이야기|목소리|얼굴|손|동행|함께|가족|노년|청년|"
                   r"작가|사진가|장인|주민", 0.3, ""),
    # recomposition — hotel/stay pieces only work with an editorial angle
    Rule("stay_editorial", r"1박|주말\s*1박|블레저|스테이|체류|머무는", 0.5,
         "'주말 1박'으로 호캉스 떠나는 Z세대"),

    # ── 2026-10-29 개정: 기획 의도 3축 가점 명시 ──
    Rule("lifetip", r"상식|노하우|팁|정리법|보관|손질|세탁|냉장고|유통기한|"
                    r"알아두|챙겨|습관\s*들이", 0.9,
         "냉장고에 보관하면 안 되는 식품들"),
    Rule("leisure_how", r"등산|트레킹|라이딩|자전거|수영|요가|필라테스|"
                        r"캠핑|러닝|걷기|산책", 0.4,
         "초가을 등산 코스"),
]



# ---------------------------------------------------------------------------
# topic classification — drives theme selection and section layout
# ---------------------------------------------------------------------------
TOPICS: list[tuple[str, str, str]] = [
    # (key, label, keyword pattern)
    # ORDER MATTERS — first match wins. Specific before generic.
    # '돌로미티(이탈리아)'를 국내 여행으로 분류하지 않으려면 해외가 국내보다 앞에 와야 한다.
    ("abroad",   "해외",      r"해외|일본|오사카|도쿄|교토|규슈|홋카이도|대만|타이베이|"
                               r"베트남|다낭|하노이|태국|방콕|치앙마이|발리|싱가포르|"
                               r"유럽|프랑스|파리|이탈리아|로마|밀라노|돌로미티|스페인|"
                               r"바르셀로나|포르투갈|리스본|체코|프라하|크로아티아|"
                               r"몽골|호주|뉴질랜드|미국|뉴욕|캐나다|아이슬란드|터키|모로코"),
    ("domestic", "국내 여행",  r"국내|근교|당일치기|주말여행|제주|서귀포|강원|경기|인천|"
                                r"전남|경북|충청|전북|경남|서울|부산|속초|양양|가평|"
                                r"남해|군산|전주|문경|나주|홍성|부여|경주|안산|원주|"
                                r"상주|김천|무주|동해|태백|정선|합천|하동|보성|담양|"
                                r"여수|통영|거제|울릉|봉화|영양|청송|울진|평창|완도|"
                                r"섬\s*여행|해변|계곡|호수|숲길|오름|둘레길|올레길"),
    ("sleep",    "수면·휴식", r"수면|숙면|불면|낮잠|휴식|번아웃|피로|잠\s*자|잠드는"),
    ("food",     "식문화",    r"식단|식문화|손맛|레시피|제철|음식|요리|한식|한정식|"
                               r"디저트|빵|커피|홍차|녹차|티타임|티코스|와인|비건|채식|"
                               r"국수|국밥|미식|맛집"),
    ("move",     "몸의 움직임", r"러닝|달리기|걷기|산책|트레킹|하이킹|등산|요가|필라테스|"
                                r"자전거|근력|스트레칭|수영|클라이밍|서핑"),
    ("outdoor",  "야외",      r"캠핑|차박|백패킹|아웃도어|글램핑|오토캠핑|별보기|"
                               r"노을|일출|불멍"),
    ("stay",     "머무는 곳",  r"호캉스|호텔|리조트|스테이|숙소|펜션|민박|한옥스테이|게스트하우스"),
    ("mind",     "마음",      r"명상|마음챙김|정신건강|불안|우울|관계|고요|"
                               r"집중|디지털\s*디톡스|마음의"),
    ("skin",     "피부·웰니스", r"피부|안티에이징|노화|보습|자외선|웰니스|스파|온천|사우나"),
    ("craft",    "장인과 물건",r"장인|공방|도자|목공|직물|염색|수공예|편집숍|서점|"
                               r"독립서점|공예|옻칠|한지"),
]


def classify_topic(title: str, summary: str = "") -> str:
    """Return the first matching topic key, or 'etc'.

    First-match (priority order), NOT highest-hit-count. Hit counting made
    '돌로미티 우정 여행기' land in 국내 여행 because the article mentioned 서울 as
    the publisher's location; priority order fixes that class of error.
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
    -99, because category is not a matter of degree. A pharma MOU with lovely
    travel keywords is still a pharma MOU.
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
