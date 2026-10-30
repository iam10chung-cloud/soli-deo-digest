# LIFE & — 주말매거진 편집 다이제스트

매주 목요일 저녁, 생활건강과 레저·여행 기사를 모아 **주말 매거진 한 호**를 이메일로 보냅니다.

수집기가 아니라 **편집자**입니다. 1,100여 건을 모아 대부분을 버리고, 톤이 맞는 8편만 남겨 테마를 붙입니다.

```
원본 1,129건 → 톤 필터 통과 685 → 중복 제거 640 → 편성 8편
```

## 표지 문구·사진 고치기 (가장 먼저 찾는 것)

`cover.txt` 두 줄 + 한 줄입니다. **자세한 안내: [COVER.md](COVER.md)**

```
가을, 서두르지 않는 걸음
이번 주 여덟 편은 걷는 일과 머무는 일에 대한 기록입니다.
photo: 3
```

| 줄 | 내용 |
|---|---|
| 1 | 커버라인 — 표지에 크게 |
| 2 | 스탠드퍼스트 — 아래 한 줄 |
| `photo:` | `3` (기사 번호) · `a.jpg` (파일) · `https://…` (URL) |

**GitHub에서 바로**: `cover.txt` 열기 → 연필 아이콘 → 고치기 → Commit changes.
다음 실행부터 적용됩니다.

우선순위: 이 파일 > LLM 생성 > 자동 폴백. 비우면 자동으로 돌아갑니다.

---
## 무엇이 다른가

| | 일반 뉴스 다이제스트 | LIFE & |
|---|---|---|
| 목적 | 조건에 맞는 것을 **모두** 담기 | **버릴 것**을 고르기 |
| 주기 | 매일 | 주 1회 |
| 결과물 | 뉴스 목록 | 테마가 있는 8편 + 커버라인 |

세 가지가 이 프로그램의 본체입니다.

**1. 톤 필터** (`lifedigest/tone.py`) — 제약사 MOU, 호텔 패키지 보도자료, 기업 사옥 르포, 출간 안내, 연예·게임·정치 기사를 걸러냅니다. 모든 규칙에 **실제로 통과했던 오탐 제목**을 주석으로 달아두었습니다. 규칙에서 예시를 지우면 다음 사람이 "정리"하다 필터를 망가뜨립니다.

**2. 중복 이력** (`lifedigest/history.py`) — 주 1회 발송이면 지난주 기사가 또 올라옵니다. `.state/seen.json`에 90일 롤링으로 기록하고, 워크플로가 매 실행 후 커밋백합니다.

**3. 제목 폭 맞춤** (`lifedigest/titles.py`) — 한글은 1자가 2칸입니다. `len()`으로 세면 틀립니다. `east_asian_width`로 표시 폭을 재고, web(44칸)·email(40칸)·md(120칸) 자리별로 맞는 제목을 고릅니다. 렌더 시점에 자르지 않으므로 잘린 제목이 나오지 않습니다.

## 빠른 시작

```bash
pip install -r requirements.txt

# 1. 수집·필터 결과만 보기 (파일 안 씀, 발송 안 함)
python life_digest.py --dry-run --explain

# 2. 제목이 각 자리에 맞는지 폭까지 확인
python life_digest.py --dry-run --explain-titles

# 3. 실제 산출물 생성
python life_digest.py

# 4. 메일 발송 + 이력 기록
python life_digest.py --email --commit-history
```

산출물은 `news_output/`에 생성됩니다:

```
issue_<시각>.json          기계 판독용
issue_<시각>.md            아카이브
issue_<시각>_email.html    600px 테이블 이메일
preview_<시각>.html        브라우저 프리뷰
```

`preview_*.html`을 브라우저로 열면 이메일 버전이 나란히 보입니다.

## 주요 옵션

| 옵션 | 설명 |
|---|---|
| `--dry-run` | 파일을 쓰지 않고 콘솔 리포트만 |
| `--explain` | **탈락 사유 전체 출력** — 필터 튜닝의 유일한 수단 |
| `--explain-titles` | 제목 폭 검사 |
| `--limit N` | 이번 호 기사 수 (기본 8) |
| `--voice sensory\|quiet\|poetic` | 제목 음성 (기본 sensory) |
| `--email` | Gmail 발송 |
| `--commit-history` | 이번 호를 이력에 기록 |
| `--no-llm` | API 키 없이 추출 요약만 |
| `--sources k1,k2` | 특정 소스만 (key는 `lifedigest/sources.py`) |
| `--no-history` | 이력 무시 (**테스트 전용**) |
| `--bodies` | 본문까지 수집 (느림, 품질↑) |

## 환경변수

`.env.example`을 복사해 `.env`로 쓰거나, 셸에서 export 하세요.

| 이름 | 필수 | 용도 |
|---|---|---|
| `MAIL_ID` / `MAIL_PASS` / `MAIL_TO` | `--email` 시 | Gmail 앱 비밀번호 |
| `GEMINI_API_KEY` | 선택 | 제목·커버라인 생성 (무료 티어 가능) |
| `GEMINI_MODEL` | 선택 | 기본 `gemini-3.8-flash` |
| `OPENAI_API_KEY` | 선택 | 위 실패 시 폴백 |

**키가 없어도 프로그램은 완전히 작동합니다.** 수집·필터·중복 제거·편성·폭 맞춤은 키와 무관합니다. 키가 없으면 제목만 원문을 다듬은 수준(`extractive`)에 머물고, 그 사실이 산출물의 `copy_engine` 필드에 기록됩니다.

### Gemini API — 2026년에 바뀐 것

키 발급은 [**aistudio.google.com/apikey**](https://aistudio.google.com/apikey)에서 2분이면 됩니다 (무료, 카드 등록 불필요).

예전 자료를 그대로 따르면 동작하지 않습니다:

| | 예전 (동작 안 함) | 지금 |
|---|---|---|
| 엔드포인트 | `models/<m>:generateContent` | `POST /v1beta/interactions` |
| 모델 | `gemini-2.0-flash` | `gemini-3.8-flash` |
| JSON 출력 | `generationConfig.responseMimeType` | `response_format: {type, mime_type}` |
| 응답 구조 | `candidates[0].content.parts[*]` | `steps[*].content[*]` |

`gemini-2.0-flash`는 **2026-06-01 셧다운**됐습니다.

## GitHub Actions

`.github/workflows/weekend-digest.yml` — 매주 목요일 20:00 KST (`0 11 * * 4` UTC).

### 설정 (3개 Secret + 1개 선택)

저장소 → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**

| Secret | 필수 | 값 |
|---|---|---|
| `MAIL_ID` | ✅ | Gmail 주소 |
| `MAIL_PASS` | ✅ | Gmail 앱 비밀번호 16자리 ([발급](https://myaccount.google.com/apppasswords), 2단계 인증 필요) |
| `MAIL_TO` | ✅ | 받을 주소 |
| `GEMINI_API_KEY` | 선택 | 제목 카피용 |

### 수동 실행

**Actions** 탭 → **LIFE & Weekend Digest** → **Run workflow**

- `dry_run` — 발송 없이 수집·필터만
- `explain` — 탈락 사유 로그 출력 (기본 켜짐)
- `explain_titles` — 제목 폭 검사
- `voice` — 제목 음성 선택
- `limit` — 기사 수

### 이력 관리

`.state/seen.json`은 **커밋되어 저장소에 남습니다.** `actions/cache`를 쓰지 않는 이유:

- 캐시는 7일 미접근 시 만료됩니다. 주 1회 작업은 그 경계에 걸리고, 한 주 거르면 이력이 날아갑니다
- 캐시 복원 실패는 조용합니다. 증상은 3주 뒤에 "왜 지난주 기사가 또 있지"로 나타납니다
- 커밋은 감사 가능합니다. 언제 무엇을 다뤘는지 git 로그에 남습니다

`.gitignore`에서 `.state/seen.json`만 예외로 열어두었습니다.

> GitHub은 저장소에 60일간 활동이 없으면 스케줄을 비활성화합니다. 이 작업은 매 실행마다 이력을 커밋하므로 활동이 발생해 자동으로 유지됩니다.

## 소스

**Google News 쿼리 16개** — `when:7d` / `when:14d` / `when:30d` 시간창이 핵심입니다. 시간창이 없으면 같은 쿼리가 수개월치 100건을 반환합니다.

**직접 피드 6개** — 여행신문, 식품음료신문, 마리끌레르, 코메디닷컴, 서울신문, 한겨레.

죽은 피드는 `sources.py`의 `DEAD_FEEDS`에 사유와 함께 기록했습니다 (404·SSL 오류). 다시 추가하지 마세요.

## 알려진 한계

- **본문 추출은 최선 노력**입니다. Google News 링크는 JS 리다이렉트라 본문을 가져오지 않고 피드 요약을 씁니다. `--bodies`는 직접 피드에만 효과가 있습니다.
- **링크는 Google News 경유**입니다. 클릭하면 Google을 거쳐 원기사로 이동합니다. 발행처 도메인은 RSS `<source url>`에서 파싱해 표시합니다.
- **LLM 없이는 제목을 다시 쓰지 못합니다.** 자르기만 하므로 어색한 제목이 남을 수 있고, `--voice` 차이도 거의 나타나지 않습니다.
- **필터는 큐레이션이지 분류기가 아닙니다.** 새 매체를 추가하면 `--explain`으로 반드시 확인하세요.

## 구조

```
life_digest.py                CLI 진입점
lifedigest/
  sources.py                  검증된 피드 + DEAD_FEEDS
  collect.py                  수집 · 제목 정규화 · 발행처 도메인
  tone.py                     3단 톤 필터 · 주제 분류
  history.py                  중복 제거 · 이력 · 편성
  titles.py                   제목 폭 계산 · 슬롯 · 음성
  compose.py                  LLM 카피 생성 + 추출 폴백
  render_email.py             테이블 이메일 (600px)
  render_web.py               브라우저 프리뷰
  render_text.py              Markdown / JSON
  mailer.py                   Gmail SMTP
.github/workflows/weekend-digest.yml
requirements.txt
sample.env
```

## 라이선스

MIT

## 이 폴더를 GitHub에 올리기

이 디렉터리 자체가 저장소 루트입니다. 별도 변환 없이 그대로 푸시하면 됩니다.
자세한 절차는 **[SETUP.md](SETUP.md)** 를 보세요.

```bash
bash push-to-github.sh <내-github-아이디>   # GitHub CLI 있으면 한 번에
```

푸시 후 Secrets 3개(`MAIL_ID` / `MAIL_PASS` / `MAIL_TO`)를 등록하고,
Actions 탭에서 첫 실행을 `dry_run = true`로 돌려보세요.

## 이미지

이메일에 이미지가 들어갑니다. 두 층입니다.

**1. 이슈 커버 (항상 있음)** — 600×240 타이포그래픽 커버를 Pillow로 합성합니다.
종이 바탕, 나눔명조 헤드라인, 모노 메타, 헤어라인. `GEMINI_API_KEY`가 있으면
대신 **AI 생성 사진 커버**를 시도하고, 실패하면 조판 커버로 돌아갑니다.

**2. 기사 썸네일** — 기사 페이지의 `og:image`를 받아 640px JPEG로 줄여 넣습니다.

### 왜 외부 URL이 아니라 CID인가

이메일 클라이언트는 접근 가능한 이미지만 표시합니다. 방법이 둘인데 같지 않습니다.

| | 외부 URL (원본 CDN 핫링크) | **CID 임베드 (채택)** |
|---|---|---|
| 설정 | 없음 | 없음 |
| 수명 | 원본 서버에 의존 | 메일과 함께 영구 |
| 리퍼러 차단 | 자주 깨짐 | 해당 없음 |
| 남의 대역폭 | 도용 | 해당 없음 |
| 메일 크기 | 작음 | 커짐 (리사이즈로 완화) |

CID는 `multipart/related` 메시지에 이미지를 첨부하고 `cid:` 로 참조하는 방식입니다.
Gmail·Outlook·Apple Mail·네이버·다음 모두 지원합니다. 모든 이미지는 640px·JPEG q78로
제한해 한 호가 약 600–900KB에 머뭅니다 (Gmail이 잘라내기 시작하는 1MB 이하).

### Google News 기사에는 사진이 붙지 않습니다

Google News 링크는 리다이렉트 페이지라 발행처의 `og:image`를 노출하지 않습니다.
유일한 후보가 Google 자체 로고(300×300)라서, 그걸 기사 사진으로 넣으면 거짓이 됩니다.
그래서 **Google News 경유 기사는 썸네일을 의도적으로 생략**합니다.
직접 피드(여행신문·마리끌레르·식품음료신문·서울신문)는 `og:image`가 정상적으로 나옵니다.

로고를 걸러내는 두 겹의 방어가 있습니다: ① Google 계열 호스트 거부,
② 420px 미만 또는 작은 정사각형(비율 0.92–1.08) 거부.

### 끄기

```bash
python life_digest.py --no-images    # 텍스트만
python life_digest.py --no-thumbs    # 커버만
```

이미지 생성이 실패해도 메일은 정상 발송됩니다. 이미지는 있으면 좋은 것이지
발송 조건이 아닙니다.

## 커버를 사진으로 (GEMINI_API_KEY)

키가 있으면 표지가 **AI 생성 사진 + 조판 오버레이**로 바뀝니다.
키가 없거나 호출이 실패하면 조판 커버로 자동 폴백합니다.

### 동작

1. 이번 호의 최다 주제를 뽑아 장면 프롬프트 선택 (`COVER_SCENES`)
2. `gemini-nano-banana-2.1` 로 16:9 사진 생성
3. 사진 위에 **마스트헤드 · 이슈 라인 · 커버라인**을 조판으로 얹음
4. 위·아래 두 겹 스크림으로 텍스트 가독성 확보

```
lifedigest/images.py
  COVER_SCENES        주제별 장면 프롬프트 (수면·식문화·국내여행 등 11종)
  make_ai_cover()     API 호출 → (미리보기 1200px, 이메일 600px)
  _overlay_type()     사진 위 조판 합성
```

### API 형식 (2026-10 확인)

```json
{
  "model": "gemini-nano-banana-2.1",
  "input": "<장면 프롬프트>",
  "response_format": {
    "type": "image",
    "mime_type": "image/jpeg",
    "aspect_ratio": "16:9",
    "image_size": "2K"
  }
}
```

이미지는 응답의 `output_image.data` (base64)에 있습니다.
`image_size`는 **대문자 K**를 써야 합니다 — `1k`는 거부됩니다.

### 주의

- **하루 1회 호출**입니다 (주 1회 발송). 무료 한도에 여유가 큽니다.
- 무료 티어는 입력이 제품 개선에 쓰일 수 있습니다. 장면 설명만 보내므로 민감정보는 없습니다.
- 생성 이미지에는 SynthID 워터마크가 들어갑니다.
- 모델을 바꾸려면 `GEMINI_IMAGE_MODEL` 환경변수를 쓰세요.

### 오버레이를 따로 쓰고 싶다면

생성한 사진에 직접 조판만 얹을 수도 있습니다.

```python
from lifedigest.images import _overlay_type
out = _overlay_type(photo_bytes, "가까운 곳으로", "스탠드퍼스트", "No. 01 · 2026.10.24")
```

## 한글 폰트 (필수)

`assets/fonts/` 에 나눔명조 WOFF2 두 개가 **저장소에 포함되어 있어야** 합니다.

```
assets/fonts/NanumMyeongjo-Regular.woff2   309 KB
assets/fonts/NanumMyeongjo-Bold.woff2      380 KB
```

Hangul 전체(U+AC00–D7A3) + ASCII + 조판용 문장부호로 서브셋했습니다.

### 왜 저장소에 넣는가

GitHub Actions의 `ubuntu-latest` 러너에는 **한글 폰트가 설치되어 있지 않습니다.**
`/usr/share/fonts/truetype/nanum` 같은 경로는 개발자 PC에는 있고 러너에는 없습니다.

그 상태에서 Pillow의 `load_default()`로 떨어지면 그 비트맵 폰트에는 한글 글리프가
없어서 커버의 한글이 **네모(두부)로** 나옵니다. 실제로 이 문제가 발생했습니다.

### 방어

`_font()`는 이제 한글을 그릴 수 없는 폰트를 **조용히 반환하지 않습니다.**
`getmask("가")`로 실제 글리프 유무를 검사하고, 없으면 `RuntimeError`를 던집니다.
커버가 두부로 나오는 것보다, 커버를 건너뛰고 이유를 알려주는 편이 낫습니다.

로그에 이렇게 나옵니다:

```
  이미지  커버 생성 + 기사 썸네일 수집 …
          커버 없음 · 썸네일 2/8
          한글 폰트를 찾지 못했습니다. assets/fonts/ 의 WOFF2 파일이 있는지 확인하세요.
```

### 폰트를 바꾸려면

같은 이름으로 교체하면 됩니다. 서브셋을 다시 만들려면:

```bash
pip install fonttools brotli
pyftsubset 원본.ttf \
  --unicodes="U+0020-007E,U+00B7,U+2013,U+2014,U+2026,U+201C,U+201D,U+2018,U+2019,U+AC00-D7A3,U+3131-318E" \
  --output-file=assets/fonts/NanumMyeongjo-Regular.woff2 \
  --flavor=woff2 --layout-features=* --no-hinting
```

나눔명조는 OFL 라이선스라 저장소에 포함해도 됩니다.

## 이미지가 첨부파일로 떨어지는 문제

Gmail이 `cid:` 이미지를 본문 대신 **종이클립 첨부**로 표시하는 실패 모드가 두 가지 있습니다.

**A) `multipart/related`를 메시지 루트로 두는 구조**

```
multipart/related          <- 루트
  multipart/alternative
    text/plain
    text/html
  image/jpeg               <- Gmail은 alternative의 형제를 첨부로 취급
```

**B) `Content-Disposition: inline` 에 `filename`을 붙이는 것** — filename이 있으면
클라이언트가 파일 칩을 그립니다.

### 올바른 구조

```
multipart/alternative          <- 루트
  multipart/alternative
    text/plain
    multipart/related          <- 이미지가 HTML 대안 안에 중첩
      text/html
      image/jpeg   Content-ID: <...>  Content-Disposition: inline  (filename 없음)
```

이미지가 HTML과 같은 `related` 안에 있으므로 "본문의 일부"로 인식됩니다.

## 호 번호

`No.` 는 **ISO 주차**입니다. 같은 주에 몇 번을 실행해도 같은 번호가 나옵니다.

```
2026-10-24 -> No. 43
2026-10-24 -> No. 43      (재실행해도 동일)
2026-10-31 -> No. 44
```

이전 버전은 발송 이력 개수 + 1 이라서, 테스트로 여러 번 돌리면 No. 01, 02, 03 ... 07
처럼 번호가 올라갔습니다. 주 단위 매거진에서 이는 틀린 동작입니다.

## AI 커버가 실패하는 이유 보기

`make_ai_cover()` 는 실패 시 이유를 함께 돌려주고, 로그에 찍힙니다.

```
커버 있음 (typographic) · 썸네일 2/8
! AI 커버 실패: 무료 한도 초과 - Quota exceeded for quota metric ...
```

조판 커버로 폴백했을 때 **왜** 사진이 안 나왔는지 항상 남습니다.

## 타임아웃

`requests` 의 `timeout` 에 숫자를 하나만 주면 **연결과 응답 대기에 같은 값**이 적용됩니다.
생성형 모델은 연결은 빠르고 응답은 느린데, 이 구조에서는 연결 단계에서 예산을 다 써
`ReadTimeout` 만 남습니다 — 요청이 길었을 뿐인데 네트워크 문제처럼 보입니다.

그래서 `(연결, 응답)` 튜플로 나눴습니다.

| 호출 | 연결 | 응답 대기 |
|---|---|---|
| 텍스트 (제목·커버라인) | 15초 | 180초 |
| 이미지 (커버 사진) | 15초 | 240초 |

타임아웃 문구도 구분합니다:

```
! gemini: 응답 지연 (180초 초과) — ReadTimeout
! AI 커버 실패: 이미지 생성 응답 지연 (240초 초과) — ReadTimeout
```

## 로그 읽는 법

```
커버 있음 (typographic) · 썸네일 2/8     ← 사진 커버가 아니라 조판으로 나감
! AI 커버 실패: 무료 한도 초과 — ...      ← 왜 사진이 안 나왔는지
```

`(typographic)` 인데 `!` 줄이 없으면 **키가 없는 것**입니다.
`!` 줄이 있으면 그 메시지가 원인입니다 — 한도, 모델명, 응답 지연, 키 거부.

## 표지 사진은 그 주 기사에서 가져옵니다

AI 이미지 생성이 무료 티어에서 막혀(`limit: 0`) 있어, **이번 호 기사의 사진**을 표지로 씁니다.
외부 API 비용이 없고, 표지가 실제로 다룬 기사와 연결됩니다.

### 순서

1. 기사 썸네일을 먼저 받습니다 (커버가 이 중에서 나오므로)
2. 사진마다 **편집 적합도**를 채점합니다
3. 가장 좋은 사진 위에 마스트헤드·커버라인을 얹습니다
4. 쓸 만한 사진이 없으면 조판 커버로 폴백합니다

### 채점 기준

```
편집 적합도 (3점 만점)
  +1  주제가 여행·산책·식탁·머묾 계열
  +1  출처가 패션 매체가 아님
  +1  제목에 화보·트레이닝 등이 없음

그다음: 가로 사진 > 해상도 > 앞선 기사
```

**3점 미만이면 커버로 쓰지 않습니다.** 패션 화보가 표지가 되는 것보다
조판 커버가 낫기 때문입니다. 실제로 마리끌레르 화보가 해상도만으로 선택된 적이 있어
이 규칙을 넣었습니다.

### 해상도

한국 뉴스 사이트의 `og:image`는 보통 600~800px입니다. 그래서 커버는
**원본 크기로 렌더**하고 절대 확대하지 않습니다 (`min(원본, 1200)`).
확대하면 흐릿해지므로, 작은 사진은 작게 쓰고 이메일에서 600px로 표시합니다.

### AI 사진 커버 (유료 티어)

`GEMINI_API_KEY`가 유료 티어면 AI 생성 사진이 우선합니다.
무료 티어에서는 `gemini-nano-banana-2.1`의 한도가 0이라 항상 실패하고,
로그에 그 사실이 남습니다.

## 사진 표지가 나오지 않을 때

로그 맨 끝에 이 블록이 찍힙니다. 커버 문제는 여기만 보면 됩니다.

```
==============================================================
 IMAGE SUMMARY  (this is the line to report if a cover is missing)
==============================================================
  cover source : photo
  thumbnails   : 2/8
==============================================================
```

`cover source` 값:

| 값 | 의미 |
|---|---|
| `photo` | 이번 호 기사 사진이 표지 — 정상 |
| `typographic` | 조판 표지 — 사진이 없거나 부적합 |
| `ai` | AI 생성 표지 (유료 티어) |

`photo_refused` 가 함께 찍히면 이유가 나옵니다:

```
[IMG] photo_refused=썸네일 0개 — 직접 피드 기사가 없거나 og:image 가 없음
[IMG] photo_refused=사진 1개 모두 520px 미만
[IMG] photo_refused=편집 적합도 부족(1/3, 사진 2개)
```

### 가장 흔한 원인: 직접 피드 기사가 없음

Google News 경유 기사는 발행처 사진을 노출하지 않습니다. 22개 소스 중 사진을 줄 수 있는
것은 직접 피드 6개뿐입니다. 그래서 편성에서 **직접 피드를 우대**합니다.

- 후보 정렬 시 직접 피드에 `+0.55` 가점 (근소한 차이를 뒤집는 정도)
- 직접 피드가 있으면 **최소 2편** 편성 (모자라면 점수 낮은 통신 기사와 교체)

### 편집 적합도

사진을 표지로 쓸지 판단하는 기준 (3점 만점, **2점 이상** 통과):

```
+1  주제가 여행·산책·식탁·머묾 계열 (etc 는 중립으로 인정)
+1  출처가 패션 매체가 아님
+1  제목에 화보·트레이닝·코듀로이 등이 없음
```

패션 화보가 표지가 되는 것을 막기 위한 장치입니다. 실제로 마리끌레르 화보가
해상도만으로 선택된 적이 있어 넣었습니다.

## 표지 사진이 나올 확률을 높이기

표지는 결국 **직접 피드 기사에 사진이 있느냐**에 달려 있습니다. Google News 경유 기사는
발행처 `og:image`를 노출하지 않으므로 사진을 줄 수 없습니다.

### 3단 폴백

```
1. 편성된 8편 중 가장 적합한 사진
2. 없으면 → 이번 주 직접 피드 전체에서 사진 탐색 (편성과 무관)
3. 없으면 → 조판 커버
```

2단계가 중요합니다. 표지가 "어떤 8편이 뽑혔는지"에 인질로 잡히지 않게 합니다.
같은 주, 같은 소스의 사진이므로 여전히 "이번 주"의 사진입니다.

### 소스 확대 (실측 후 추가)

| 소스 | og:image | 추가 |
|---|---|---|
| 트래블데일리 | 3/3 | ✅ |
| 투어코리아 | 3/3 | ✅ |
| 우먼센스 | 3/3 | ✅ |
| 헬스경향 | 3/3 | ✅ |
| 헬스조선 | 0 items | ❌ |
| 하이닥 | 0 items | ❌ |
| 푸드투데이 | 0 items | ❌ |
| 레이디경향 | 0 items | ❌ |
| 여행레저신문 | ConnectionError | ❌ |
| 월간산 | ConnectionError | ❌ |
| 캠핑매거진 | ConnectionError | ❌ |
| 아웃도어뉴스 | SSLError | ❌ |

결과: 직접 피드 6개 → **10개**, 전체 22개 → **26개** 소스.

### 실측 효과

| | 이전 | 이후 |
|---|---|---|
| 썸네일 | 1/8 | **4/8** |
| 표지 | 조판 (불규칙) | **사진** |

## 표지 제목이 사진과 어긋나는 문제

A cover photograph used to be chosen **after** the copy was written, so the
line could never describe the picture — a photo of fried chicken could sit under
"걷는 사람들".

### 순서를 뒤집었습니다

```
1. 기사 썸네일 수집
2. 표지 사진 선택  →  photo_article (몇 번 기사인지)
3. 카피 생성       →  cover_line 이 그 기사를 가리킴
4. 표지 조판       →  이제야 글자를 얹음 (finish_cover)
```

조판은 두 단계입니다. 사진은 먼저 받고, 글자는 카피가 나온 뒤에 얹습니다.
`collect_images(want_cover=False)` → 카피 → `finish_cover()`.

### 프롬프트에 앵커를 넣습니다

```
**중요**: 이번 호 표지 사진은 아래 기사에서 가져옵니다.
"또 다른 캐나다 여행 법"
cover_line 은 반드시 이 기사의 장면을 가리켜야 합니다.
```

LLM이 없을 때(extractive)도 앵커를 씁니다. 제목에서 커버라인을 뽑아냅니다.

```
표지 사진 출처: 06. 또 다른 캐나다 여행 법
카피  extractive · 음성 sensory  "또 다른 캐나다 여행"
```

### 함정

`korean_title` 은 **compose() 가 채우는 값**입니다. 그 전에 읽으면 항상 빈 문자열이라
앵커가 조용히 사라집니다. 원제목(`title_key`)을 읽어야 합니다.

## 여행 상품 기사 차단

`직항으로`, `골프`, `라운딩`, `카지노`, `면세점`, `관광 상품`, `특가`, `취항`, `노선 신설`
등은 여행사 상품 기사입니다. 편집 기사가 아니므로 차단합니다.

## 표지 중복과 인물 사진

### 마스트헤드 중복

사진 표지는 **이미 LIFE & 가 합성되어 있습니다.** 그 위에 HTML 마스트헤드를 88px로
또 찍으면 로고가 두 번 나옵니다.

```
커버 있음 → HTML 마스트헤드 생략 (이미지가 곧 마스트헤드)
커버 없음 → HTML 마스트헤드 88px 표시
```

실제 표지는 원래 그렇습니다. 로고가 사진에 인쇄되어 있으면 위에 또 찍지 않습니다.

### 인물 사진

보도용 인물 사진(의사·연구자 등)은 매거진 썸네일로 부적합합니다. 기사 칼럼 폭을
가득 채우면 프로필 기사처럼 보이지만 실제로는 안내용 사진입니다.

두 단계로 거릅니다:

| 검사 | 기준 |
|---|---|
| 비율 | 세로가 가로의 1.15배 이상이면 거부 |
| 얼굴 | 프레임의 5.5% 이상을 얼굴이 차지하면 거부 |

얼굴 검출은 OpenCV Haar 캐스케이드를 씁니다. 모델 다운로드가 필요 없고
CI 러너에서 오프라인으로 동작합니다.

```
headshot.jpg  880x1168  headshot=True    ← 거부
photo.jpg    2048x1152  headshot=False   ← 통과
spare.jpg    1400x1050  headshot=False   ← 통과
```

**주의**: `opencv-python-headless>=4.9,<5` 로 고정해야 합니다. OpenCV 5에서
`cv2.CascadeClassifier` 가 제거되어 얼굴 검출이 조용히 실패합니다.
코드에도 `hasattr` 가드가 있어 없는 경우 그 검사만 건너뜁니다.

사진이 없으면 썸네일을 **생략**합니다. 작은 프로필 사진을 넣는 것보다
텍스트만 있는 편이 낫습니다.

## 사진 위 텍스트가 묻히는 문제

스크림을 **고정 밝기로 칠하면 안 됩니다.** 정오의 번화가처럼 밝은 사진에서는
부족하고, 해질녘 골목처럼 어두운 사진에서는 사진 자체를 죽입니다.

### 사진을 재서 스크림을 정합니다

```python
top_lum = 밝기(상단 34% 영역)     # 마스트헤드가 놓이는 곳
bot_lum = 밝기(하단 38% 영역)     # 커버라인이 놓이는 곳
strength = 0.32 + 0.68 × min(1, lum / 210)
```

밝은 곳일수록 스크림이 진해지고, 어두운 곳은 거의 그대로 둡니다.

### 이슈 라인은 그림자로

`NO. 44 · 2026.10.26` 은 10px 모노 얇은 글씨라 사진에서 가장 먼저 사라집니다.
스크림을 더 진하게 하면 사진이 죽으므로, **1px 잉크 그림자**를 넣었습니다.
마스트헤드에도 같은 처리를 합니다.

```
어두운 사진 → 스크림 약함, 사진 보존
밝은 사진   → 스크림 강함, 텍스트 확보
```

## 실행이 3분 걸리는 이유와 대응

| 단계 | 시간 |
|---|---|
| 26개 소스 수집 | ~40초 |
| 톤 필터 · 중복 제거 | ~10초 |
| 제목 생성 (Gemini) | ~20초 |
| 기사 사진 수집 | **~60–90초** |
| 조판 · 발송 | ~10초 |

사진 수집이 가장 깁니다. 기사 8편의 원문 페이지를 각각 열어 `og:image` 를 찾고,
이미지를 내려받아 리사이즈합니다. 실패한 기사도 재시도하므로 이 단계가 대부분을 차지합니다.

### 기다리는 동안 상태를 보이게

- **스텝을 나눴습니다** — `의존성 설치` / `수집 · 편집 · 발송` / `이력 기록`.
  한 덩어리로 두면 3분간 아무 표시가 없다가 갑자기 끝나 정지처럼 보입니다.
- **`python -u`** — 출력 버퍼링을 끕니다. 이게 없으면 로그가 프로세스 종료
  시점에 몰아서 나와서, 돌고 있는지 알 수 없습니다.
- **단계마다 시각을 찍습니다** — `[20:31:07]` 형식이라 어디서 머무는지 보입니다.
- **잡 이름을 한글로** — `digest` 대신 `LIFE & 주말호 만들기`.

## 표지 조판 규칙

### 마스트헤드

`LIFE &` 를 사진 폭의 **58/600 ≈ 9.7%** 로 그립니다 (600px 기준 58px).

```
600px 폭 → 58px     (이전 30px)
1200px 폭 → 116px
```

주간지 표지에서 워드마크는 가장 큰 요소입니다. 사진 위 작은 캡션처럼 보이면
매거진이 아니라 블로그처럼 읽힙니다.

### 이슈 라인은 사진에 넣지 않습니다

`No. 44 · 2026.10.26 · SEOUL` 은 **이메일 상단 스트립**에만 인쇄합니다.
사진에도 합성하면 같은 문자열이 두 번 나오고, 두 번째는 사진에서 가장 복잡한
영역 위에 놓여 읽히지 않습니다.

### 상단 여백

Pillow는 폰트의 **라인 박스 상단**을 기준으로 그리기 때문에, 큰 세리프는 실제 글자
위쪽에 여백이 거의 없습니다. `textbbox` 로 실제 글리프 상자를 재서 cap top이
정확히 `pad` 에 오도록 배치합니다.

```python
bb = d.textbbox((0, 0), "LIFE &", font=mast_font)
draw_y = pad - bb[1]        # cap top lands on pad
```

스크림은 `floor=0.42, span=0.58` 로 올렸습니다. 마스트헤드가 커진 만큼
상단 보호 영역도 넓어야 합니다.

## 표지 문구를 직접 고치기

"이번 호는 무엇에 관한 것인가" 는 추론할 수 없습니다. 여덟 개의 헤드라인을 평균 내도
테마가 나오지 않고, 표지 사진을 준 기사에서 앵커를 가져오면 종종 명백히 틀립니다.

그래서 **사람이 쓴 문구가 모든 것보다 우선**합니다.

### 방법 1 — `cover.txt` (권장)

저장소 루트에 `cover.txt` 를 만듭니다. **첫 줄이 커버라인, 둘째 줄이 스탠드퍼스트**입니다.

```
가을, 서두르지 않는 걸음
이번 주 여덟 편은 걷는 일과 머무는 일에 대한 기록입니다.
```

커밋하면 다음 실행부터 적용됩니다. 두 줄을 지우면 자동 생성으로 돌아갑니다.
빈 줄 뒤는 주석이라 파일에 설명을 넣어둘 수 있습니다.

### 방법 2 — 이번 주 문구로 초안 만들기

```bash
python life_digest.py --write-cover
```

이번 호의 자동 생성 문구로 `cover.txt` 를 채우고 종료합니다. 백지에서 시작하지 않고
**프로그램이 쓴 문장을 고쳐 쓰는** 방식입니다.

```
  cover  cover.txt 작성 완료
         또 다른 캐나다 여행
         이번 주 8편. 또 다른 캐나다 여행에서 시작해 주말의 속도로 이어집니다.
```

### 방법 3 — 다른 경로 지정

```bash
python life_digest.py --cover my-cover.txt
```

### 우선순위

```
1. cover.txt (또는 --cover 파일)     ← 사람이 쓴 것
2. LLM 커버라인
3. 추출 폴백 (앵커 기반)
```

로그에 어느 것이 쓰였는지 나옵니다:

```
  표지  직접 지정  "가을, 서두르지 않는 걸음"  (cover.txt)
  표지  자동 생성  "또 다른 캐나다 여행"  (cover.txt 로 직접 지정 가능)
```

### Actions에서 쓰려면

`cover.txt` 를 저장소에 커밋해두면 워크플로가 자동으로 읽습니다. 웹 UI에서 고치려면
GitHub에서 `cover.txt` 를 열어 연필 아이콘으로 편집하고 커밋하면 됩니다.

## 표지 사진도 직접 고르기

문구와 마찬가지로 사진도 사람이 지정할 수 있습니다. `cover.txt` 에 `photo:` 줄을 추가합니다.

```
가을, 서두르지 않는 걸음
이번 주 여덟 편은 걷는 일과 머무는 일에 대한 기록입니다.
photo: 3
```

| 값 | 의미 |
|---|---|
| `photo: 3` | 이번 호 3번 기사 사진 |
| `photo: my.jpg` | 저장소 안의 이미지 파일 |
| `photo: https://…` | 이미지 URL |

위치에 구애받지 않습니다. 두 줄 뒤든 주석 아래든 상관없이 읽습니다.
UI 조작을 늘리지 않으려고 파일 한 곳에 모았습니다.

### 글자가 많은 사진은 자동으로 거부

보도용 협력 간담회 사진은 배경에 큰 글자가 인쇄되어 있습니다. 그런 사진을 표지로 쓰면
**LIFE & 마스트헤드와 정면으로 충돌**합니다.

`_is_text_heavy()` 가 상단 42% 영역의 엣지를 분석해 글자 덩어리를 찾습니다.

```
보도 배너 (글자 많음)  → True   거부
한옥 골목 (풍경)       → False  통과
기차 창가 (풍경)       → False  통과
```

판정 기준:
- 캐니 엣지 → 모폴로지 닫힘으로 글자 획을 단어 블록으로 병합
- 블록이 가로로 길고(1.2:1 이상), 밴드 높이의 1/3 이하, 프레임 폭의 70% 이하
- 그런 블록이 밴드 면적의 5.5% 이상이면 글자 과다

하늘·벽 같은 큰 면은 폭·높이 조건에서 걸러지므로 오탐이 없습니다.

### 3중 방어

| 검사 | 거부 대상 |
|---|---|
| 비율 · 얼굴 | 인물 프로필 사진 |
| 글자 밀도 | 보도 배너, 포스터, 간판 클로즈업 |
| 편집 적합도 | 패션 화보, 광고 |

전부 통과한 사진 중에서 가장 좋은 것을 씁니다. 하나도 없으면 조판 커버로 폴백합니다.

## "not a git repository" 가 나올 때

GitHub 문제가 아닙니다. 이 폴더가 아직 git 저장소가 아니라는 뜻입니다.
`git add -A` 를 하려면 그 전에 `git init` 이 필요합니다.

```bash
bash push-to-github.sh 내아이디     # git init 포함
```

직접 하려면:

```bash
git init
git branch -M main
git add -A
git commit -m "feat: weekly weekend-magazine digest"
git remote add origin https://github.com/내아이디/life-weekend-digest.git
git push -u origin main
```

### 점검 스크립트

```bat
check-setup.bat
```

Windows에서 더블클릭하면 폴더 위치, `.github` 존재 여부, 한글 폰트, git 설치를
확인합니다. 아무것도 변경하지 않습니다.

### `.github` 가 안 보이는 이유

`.github` 와 `.state` 는 **점으로 시작하는 숨김 폴더**입니다. Windows 탐색기는
기본적으로 숨깁니다. **보기 → 표시 → 숨긴 항목** 을 켜야 보입니다.

이 폴더가 없으면 워크플로가 GitHub에 올라가지 않아 자동 실행이 안 됩니다.
`check-setup.bat` 이 이걸 확인합니다.

### 푸시 오류 대조표

| 메시지 | 원인 | 해결 |
|---|---|---|
| `not a git repository` | `git init` 안 함 | `push-to-github.sh` 사용 |
| `Repository not found` | 저장소 없음 | github.com/new (README 추가 금지) |
| `Authentication failed` | 자격 증명 | `git config --global credential.helper manager` |
| `refspec main does not match` | 커밋 없음 | `git add -A && git commit` |
| `failed to push some refs` | 원격에 커밋 있음 | `git pull --rebase origin main` |

`push-to-github.sh` 는 이 경우들을 미리 확인하고, 실패하면 성공 메시지를 찍지 않습니다.

## Windows — 한 번에 설정

```
setup-windows.bat   ← 더블클릭
```

폴더 확인 → Python 확인 → **패키지 설치** → git 초기화 → GitHub 푸시까지
한 번에 처리합니다. 각 단계마다 `[OK]` 또는 `[STOP]`과 이유를 출력합니다.

### `python check-setup.py` 가 안 될 때

`C:\Users\user>` 에서 실행하면 그 폴더에 파일이 없습니다.
파일은 `Downloads\repo` 안에 있습니다.

```bat
cd %USERPROFILE%\Downloads\repo
python check-setup.py
```

`setup-windows.bat` 은 **자기 위치로 자동 이동**하므로 이 문제가 없습니다.

### Python 3.14

설치되는 패키지 모두 3.14를 지원합니다. `opencv-python-headless` 는 `cp37-abi3`
안정 ABI 바퀴로 배포되어 특정 버전에 묶이지 않습니다.

| 패키지 | 3.14 |
|---|---|
| Pillow · numpy · requests · feedparser · beautifulsoup4 | ✅ |
| opencv-python-headless | ✅ `cp37-abi3` |

### 배치 파일이 깨져 보이면

`?????` 가 잔뜩 나오거나 "내부 또는 외부 명령이 아닙니다" 가 뜨면 인코딩 문제입니다.

`.bat` 파일은 **ASCII + CRLF** 로 저장해야 합니다. UTF-8 한글이나 LF 줄바꿈이
들어가면 cmd.exe가 파일 전체를 한 줄로 읽어 명령이 전부 깨집니다.

이 저장소의 `*.bat` 은 그렇게 저장돼 있습니다. 수정할 때도 지켜주세요.
확실하려면 Python 스크립트를 쓰세요 — 인코딩 문제가 없습니다.
