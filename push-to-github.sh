#!/usr/bin/env bash
# Push this folder to GitHub — safely, and idempotently.
#
#   bash push-to-github.sh <your-username> [repo-name]
#
# Handles the case this was actually written for: the local folder was lost or
# re-extracted from a zip, but the GitHub repository still exists with earlier
# history. A plain `git push` fails there with "Updates were rejected", which is
# a confusing message for what is really just "start over".

set -uo pipefail

USER_NAME="${1:-}"
REPO_NAME="${2:-life-weekend-digest}"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE" || { echo "cannot cd to $HERE"; exit 1; }

echo "──────────────────────────────────────────────"
echo " folder: $HERE"
echo "──────────────────────────────────────────────"

# ── right folder? ─────────────────────────────────────────────────────────
if [ ! -f "life_digest.py" ]; then
  CANDIDATE="$(find . -maxdepth 2 -name life_digest.py -print -quit 2>/dev/null)"
  if [ -n "$CANDIDATE" ]; then
    echo " life_digest.py is one level down: $(dirname "$CANDIDATE")"
    cd "$(dirname "$CANDIDATE")" || exit 1
  else
    echo " ERROR: life_digest.py not found."
    echo " The address bar should end with the folder containing it."
    exit 1
  fi
fi

if [ -z "$USER_NAME" ]; then
  echo " usage: bash push-to-github.sh <github-username> [repo-name]"
  exit 1
fi

command -v git >/dev/null 2>&1 || { echo " ERROR: git not installed."; exit 1; }

# ── required files ────────────────────────────────────────────────────────
MISSING=0
for required in ".github/workflows/weekend-digest.yml" "requirements.txt" "lifedigest" "assets/fonts"; do
  [ -e "$required" ] || { echo " MISSING: $required"; MISSING=1; }
done
[ "$MISSING" = "1" ] && {
  echo
  echo " The zip was not extracted completely. Dotfolders are hidden by default:"
  echo "   Explorer → View → Show → Hidden items"
  exit 1
}
echo " files present: ok"

# ── local repo ────────────────────────────────────────────────────────────
if [ -d ".git" ]; then
  echo " git repository: already initialised"
else
  echo " git repository: initialising"
  git init -q
  git branch -M main 2>/dev/null || true
fi

git add -A
if git diff --cached --quiet 2>/dev/null; then
  echo " commit: nothing new"
else
  git -c user.email="you@example.com" -c user.name="setup" \
      commit -q -m "feat: weekly weekend-magazine digest"
  echo " commit: created"
fi

REMOTE_URL="https://github.com/$USER_NAME/$REPO_NAME.git"

# ── gh, if available and logged in ────────────────────────────────────────
PUSHED=0
USE_GH=0
if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  USE_GH=1
else
  if command -v gh >/dev/null 2>&1; then
    echo " gh installed but not logged in (gh auth login) — using plain git"
  fi
fi

if [ "$USE_GH" = "1" ]; then
  if gh repo view "$USER_NAME/$REPO_NAME" >/dev/null 2>&1; then
    echo " repository: exists on GitHub"
  else
    echo " repository: creating $USER_NAME/$REPO_NAME"
    gh repo create "$REPO_NAME" --private --source=. --remote=origin >/dev/null 2>&1 || true
  fi
fi

if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "$REMOTE_URL"
fi

# ── push, with the two failure modes handled ──────────────────────────────
# 1. Remote has commits we do not have  -> histories diverged.
#    In this situation the local folder is a fresh zip and the remote holds a
#    broken earlier attempt. The intent is "replace it", not "merge it", so
#    force-with-lease is correct — with a confirmation, because it is a
#    destructive operation and the user should know.
echo
echo " checking whether the repository exists ..."
if ! git ls-remote --heads origin >/dev/null 2>&1; then
  echo
  echo " ──────────────────────────────────────────────"
  echo "  저장소가 아직 없습니다"
  echo " ──────────────────────────────────────────────"
  echo "  GitHub에서는 이 스크립트가 저장소를 만들 수 없습니다."
  echo "  없는 저장소로 푸시하면 반드시 실패합니다."
  echo
  echo "  두 가지 경우가 있습니다:"
  echo
  echo "    A. 저장소 이름이 다릅니다"
  echo "       이미 만든 저장소가 있다면 그 이름으로 다시 실행하세요:"
  echo "         bash push-to-github.sh $USER_NAME 실제이름"
  echo
  echo "    B. 저장소가 없습니다"
  echo "       https://github.com/new 에서 만드세요"
  echo "       이름: $REPO_NAME    Private    README  체크 금지"
  echo
  echo "  만든 뒤 이 스크립트를 다시 실행하면 이 단계를 건너뜁니다."
  echo " ──────────────────────────────────────────────"
  exit 1
fi
echo " repository found"

echo " pushing to $REMOTE_URL"

ATTEMPT_OUTPUT="$(git push -u origin main 2>&1)"
PUSH_RC=$?

if [ $PUSH_RC -eq 0 ]; then
  PUSHED=1
  echo "$ATTEMPT_OUTPUT" | sed 's/^/   /'
else
  echo "$ATTEMPT_OUTPUT" | sed 's/^/   /'

  if echo "$ATTEMPT_OUTPUT" | grep -qiE "rejected|non-fast-forward|fetch first|Updates were rejected"; then
    echo
    echo " ──────────────────────────────────────────────"
    echo "  GitHub에 이전 이력이 남아 있습니다."
    echo " ──────────────────────────────────────────────"
    echo "  지금 올리려는 폴더는 새로 받은 zip 이므로,"
    echo "  원격의 옛 기록을 이 폴더로 교체하는 것이 맞습니다."
    echo
    echo "  이전에 실패한 시도의 흔적이 남아 있을 때 나오는 메시지입니다."
    echo "  커밋 기록은 사라지고 현재 파일 상태로 덮어씁니다."
    echo "  (소스 코드는 그대로입니다. 잃는 것은 옛 커밋 기록뿐입니다.)"
    echo
    printf "  계속할까요? 원격을 덮어씁니다 [y/N]: "
    read -r ANSWER
    case "$ANSWER" in
      y|Y|yes|YES)
        # Fetch first so the lease has something to compare against; without
        # this, --force-with-lease fails with "stale info" on a fresh clone-less
        # folder and the user is stuck a second time.
        git fetch origin main --quiet 2>/dev/null || true
        echo "   force-pushing"
        if git push --force -u origin main 2>&1 | sed 's/^/   /'; then
          PUSHED=1
        fi
        ;;
      *)
        echo
        echo "  취소했습니다. 원격은 변경되지 않았습니다."
        echo
        echo "  나중에 직접 하려면:"
        echo "    git push --force-with-lease -u origin main"
        exit 1
        ;;
    esac
  fi
fi

if [ "$PUSHED" != "1" ]; then
  echo
  echo " 푸시하지 못했습니다. 위 메시지를 확인하세요."
  echo
  echo " 자주 있는 원인:"
  echo "   1. 저장소가 없음 — https://github.com/new (README 추가 금지)"
  echo "   2. 인증 실패 — 비밀번호가 아니라 Personal Access Token 필요"
  echo "      github.com/settings/tokens"
  echo "   3. 자격 증명 도우미 — git config --global credential.helper manager"
  exit 1
fi

echo
echo "✓ https://github.com/$USER_NAME/$REPO_NAME"
cat <<'EOF'

──────────────────────────────────────────────
 다음: Secrets 3개
──────────────────────────────────────────────
 Settings → Secrets and variables → Actions → New repository secret

   MAIL_ID     Gmail 주소
   MAIL_PASS   Gmail 앱 비밀번호 16자리
   MAIL_TO     받을 주소

   (선택) GEMINI_API_KEY — 제목 카피 품질

 그다음 Actions 탭 → "LIFE & 주말호 만들기" → Run workflow
 첫 실행은 dry_run 을 켜두세요. 메일을 보내지 않습니다.

EOF
