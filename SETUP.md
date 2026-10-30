# 설치와 배포

## 두 파일의 역할

| 파일 | 언제 | 하는 일 |
|---|---|---|
| `setup-windows.bat` | **처음 한 번** | 폴더 확인 · Python 확인 · 패키지 설치 · git 초기화 · 첫 푸시 |
| `push.bat` | **그다음부터** | 변경 커밋 · 푸시 |

`setup-windows.bat` 을 매번 돌려도 되지만, 아이디를 다시 묻고 패키지를 확인합니다.
일상적인 수정 후에는 `push.bat` 이 빠릅니다.

```
표지 문구 고침  →  push.bat
이미지 추가     →  push.bat
프로그램 수정   →  push.bat

새 PC에서 시작  →  setup-windows.bat
```

---

## 한 번만 실행

```
setup-windows.bat   ← 더블클릭
```

이 파일 하나가 전부 처리합니다.

1. 폴더가 맞는지 확인
2. `.github` 워크플로가 있는지 확인
3. Python 확인
4. **패키지 설치** (`pip install -r requirements.txt`)
5. 프로그램이 실행되는지 확인
6. git 저장소 초기화 + 커밋
7. GitHub 푸시 (아이디를 물어봅니다)

각 단계마다 `[OK]` 또는 `[STOP]`과 이유를 출력합니다.

---

## 왜 `python check-setup.py` 가 안 됐나

`C:\Users\user>` 에서 실행하면 그 폴더에 `check-setup.py` 가 없습니다.
파일은 `Downloads\repo` 안에 있습니다.

**해결**: 파일이 있는 폴더로 먼저 이동합니다.

```bat
cd %USERPROFILE%\Downloads\repo
python check-setup.py
```

또는 탐색기에서 `repo` 폴더를 열고 주소창에 `cmd` 를 입력하면 그 폴더에서 열립니다.

`setup-windows.bat` 은 더블클릭하면 **자기 위치로 자동 이동**하므로 이 문제가 없습니다.

---

## Python 3.14 에 대해

`requirements.txt` 의 패키지들은 3.14에서 설치됩니다.

| 패키지 | 3.14 지원 |
|---|---|
| Pillow | ✅ |
| numpy | ✅ |
| opencv-python-headless | ✅ (`cp37-abi3` 안정 ABI 바퀴) |
| requests · feedparser · beautifulsoup4 | ✅ |

`opencv-python-headless` 는 `cp37-abi3` 로 배포되어 특정 Python 버전에 묶이지 않습니다.
소스 빌드가 아니라 미리 만들어진 바퀴가 설치됩니다.

**상한 `<5` 는 의도적입니다.** OpenCV 5 에서 `cv2.CascadeClassifier` 가 제거되어
얼굴 검출이 조용히 실패하고, 표지에 인물 사진이 들어갑니다.

---

## 설치가 실패하면

```
[STOP] Package install failed.
```

이 경우 대개 셋 중 하나입니다.

**1. pip가 오래됨**
```bat
python -m pip install --upgrade pip
```

**2. 사내망 / 프록시**
```bat
python -m pip install -r requirements.txt --proxy http://주소:포트
```

**3. Visual Studio Build Tools 필요**
`opencv-python-headless` 는 바퀴가 있어 보통 필요 없지만, 다른 패키지가
소스 빌드를 시도하면 필요합니다. https://visualstudio.microsoft.com/visual-cpp-build-tools/

---

## 푸시가 실패하면

| 메시지 | 원인 | 해결 |
|---|---|---|
| `not a git repository` | `git init` 안 함 | `setup-windows.bat` 이 해줍니다 |
| `Repository not found` | 저장소 없음 | github.com/new (README 추가 금지) |
| `Authentication failed` | 비밀번호 대신 토큰 필요 | github.com/settings/tokens |
| `refspec main does not match` | 커밋 없음 | `git add -A && git commit -m init` |

GitHub는 2021년부터 **비밀번호 인증을 막았습니다.** Personal Access Token이 필요합니다.
`setup-windows.bat` 이 푸시 직전에 이 안내를 출력합니다.

---

## 푸시 후

**Settings → Secrets and variables → Actions → New repository secret**

| 이름 | 값 |
|---|---|
| `MAIL_ID` | Gmail 주소 |
| `MAIL_PASS` | Gmail 앱 비밀번호 16자리 ([발급](https://myaccount.google.com/apppasswords)) |
| `MAIL_TO` | 받을 주소 |
| `GEMINI_API_KEY` | 선택 — 제목 카피 품질 |

**Actions → LIFE & Weekend Digest → Run workflow**
첫 실행은 `dry_run` 을 켜두세요. 메일을 보내지 않습니다.

---

## 매주 문구 고치기

`cover.txt` 두 줄만 고치면 됩니다.

```
가을, 서두르지 않는 걸음
이번 주 여덟 편은 걷는 일과 머무는 일에 대한 기록입니다.
photo: 3
```

GitHub에서 이 파일을 열고 연필 아이콘 → 커밋. 다음 실행부터 적용됩니다.

## repo 폴더를 지웠다가 다시 받은 경우

**그냥 zip 받아서 푸시하면 실패합니다.**

GitHub 저장소에는 이전 시도의 커밋 기록이 남아 있는데, 새로 받은 zip은
그 기록을 모릅니다. git은 이걸 "남의 작업을 덮어쓰려 한다"고 보고 거부합니다.

```
! [rejected]  main -> main (fetch first)
error: failed to push some refs
hint: Updates were rejected because the remote contains work that you do
hint: not have locally.
```

### 스크립트가 처리합니다

`setup-windows.bat` 또는 `push-to-github.sh` 가 이 메시지를 인식하면
**덮어쓸지 물어봅니다.**

```
  ------------------------------------------------------------
   GitHub already has history for this repository.
  ------------------------------------------------------------
   The folder being uploaded is a fresh copy, so the right
   action is to replace the remote history with it.

   Commit history will be replaced. Files are not lost -
   only the old commits.

  Overwrite the remote? [y/N]:
```

`y` 를 입력하면 `git push --force` 로 교체합니다.

**잃는 것**: 옛 커밋 기록. 옛 소스 코드는 이미 지운 폴더에 있었으므로 어차피 없습니다.
**잃지 않는 것**: 지금 폴더의 모든 파일.

### 직접 하려면

```bash
cd %USERPROFILE%\Downloads\repo
git init
git branch -M main
git add -A
git commit -m "feat: weekly weekend-magazine digest"
git remote add origin https://github.com/아이디/life-weekend-digest.git
git fetch origin main
git push --force -u origin main
```

`git fetch` 를 먼저 하는 이유: `--force-with-lease` 는 원격을 한 번도 받지 않은
폴더에서 `stale info` 로 거부합니다. 여기서는 `--force` 가 맞습니다 —
사용자가 방금 "덮어쓴다"고 확인했기 때문입니다.

### 처음부터 다시 만들고 싶다면

GitHub에서 저장소를 지우고 새로 만드는 편이 더 깔끔할 때도 있습니다.
**Settings → 맨 아래 Danger Zone → Delete this repository**

그 뒤 `setup-windows.bat` 을 실행하면 새 저장소로 올라갑니다.

## 저장소를 지운 뒤에는?

**`setup-windows.bat` 이 저장소를 만들어 주지 않습니다.** GitHub는 스크립트에서
저장소를 만들려면 별도 인증(gh CLI)이 필요하고, 그것까지 요구하면 설정이 더 복잡해집니다.

그래서 순서는 이렇습니다.

```
1. GitHub에서 Delete this repository
2. https://github.com/new 에서 새 저장소 만들기
   이름: life-weekend-digest   /   Private   /   README 추가 금지
3. setup-windows.bat 더블클릭
```

스크립트가 저장소 존재를 먼저 확인하므로, 없으면 **"먼저 만들어 주세요"** 라고
정확히 알려줍니다. 이전 버전은 없는 저장소에 푸시를 시도하고 그 실패를
"이력 충돌"로 오진했습니다.

### 두 가지 실패는 다릅니다

| 상황 | 증상 | 해결 |
|---|---|---|
| 저장소가 없음 | `Repository not found` | github.com/new 에서 생성 |
| 저장소는 있는데 이력이 다름 | `Updates were rejected` | 덮어쓰기 확인 후 강제 푸시 |

`ls-remote` 로 먼저 확인해서 둘을 구분합니다.

```
 checking whether the repository exists ...

 ──────────────────────────────────────────────
  저장소가 아직 없습니다
 ──────────────────────────────────────────────
  먼저 만들어 주세요:
    1. https://github.com/new 열기
    2. 이름: life-weekend-digest
```

### 저장소를 지우지 않고 넘어가려면

지우지 않아도 됩니다. `setup-windows.bat` 이 기존 이력을 감지하면
"Overwrite the remote? [y/N]" 을 물어보고, `y` 를 입력하면 교체합니다.

## 첫 커밋에서 경고가 쏟아질 때

```
warning: in the working copy of 'README.md', LF will be replaced by CRLF
warning: in the working copy of 'life_digest.py', LF will be replaced by CRLF
... (파일마다 한 줄씩)
```

**무해합니다.** Windows의 `core.autocrlf=true` 기본값 때문에 git이 미리 알려주는
것이고, 커밋은 정상적으로 됩니다. `[OK] committed` 가 나오면 성공입니다.

줄이 너무 많아 실제 출력이 묻히므로 `.gitattributes` 로 정리했습니다.

```
*.bat   text eol=crlf     Windows 배치 파일은 CRLF 고정
*.py    text eol=lf       소스는 LF
*.png   binary            이미지는 건드리지 않음
```

이게 중요한 이유는 경고 제거만이 아닙니다. **`.bat` 파일이 LF로 변환되면
cmd.exe가 깨뜨립니다.** `.gitattributes` 가 그걸 막습니다.

### 이미 커밋한 뒤라면

```bat
git rm --cached -r .
git reset --hard
```

그다음 다시 `git add -A` 하면 새 규칙이 적용됩니다.

## "The repository does not exist yet" 인데 저장소는 있다

**이름이 다를 때 나옵니다.**

스크립트는 기본값 `life-weekend-digest` 를 찾습니다. 실제 저장소 이름이
`life-magazine` 이라면 그 주소는 존재하지 않으므로 이 메시지가 뜹니다.
없는 저장소와 이름이 다른 저장소는 구분할 수 없습니다 — 둘 다 404 이기 때문입니다.

### 해결

**A. 이름을 지정해서 다시 실행**

```bat
bash push-to-github.sh iam10chung-cloud life-magazine
```

또는 `setup-windows.bat` 실행 중 `Repository name` 에서 실제 이름을 입력합니다.

**B. 이미 실행 중이었다면**

이전 버전은 이름이 다르면 **다시 물어보지 않고 끝났습니다.**
지금은 이름을 다시 입력받고 재시도합니다.

```
  github.com/iam10chung-cloud/life-weekend-digest  was not found.

   Two possibilities:

     A) The repository has a different name.
        Type the real name below and it will be tried again.

     B) It does not exist yet.
        https://github.com/new

  Repository name (or blank to stop):
```

### 이름을 통일하는 편이 낫습니다

매주 자동 실행되므로 이름이 헷갈리면 다음에 또 막힙니다. 둘 중 하나를 권합니다.

- GitHub에서 **Settings → Repository name → Rename** 으로 `life-weekend-digest` 로 변경
- 또는 `setup-windows.bat` 에서 `life-magazine` 을 입력하고 그대로 사용

### 확인 방법

브라우저에서 주소를 직접 열어보면 확실합니다.

```
https://github.com/iam10chung-cloud/life-magazine          → 열리면 이 이름
https://github.com/iam10chung-cloud/life-weekend-digest   → 404 면 다른 이름
```
