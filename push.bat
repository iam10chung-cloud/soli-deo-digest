@echo off
REM ============================================================
REM  push.bat - everyday push
REM
REM  Use this after setup-windows.bat has run once.
REM  It does NOT install packages and does NOT ask for your username;
REM  the remote is already configured.
REM
REM  setup-windows.bat  = first time only (folder check, pip, git init)
REM  push.bat           = from then on (commit + push)
REM ============================================================
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo ============================================================
echo  LIFE ^& - push
echo ============================================================
echo.

REM ---------- sanity ----------
if not exist life_digest.py (
  echo  [STOP] Wrong folder. life_digest.py is not here.
  echo.
  pause
  exit /b 1
)

if not exist .git (
  echo  [STOP] This folder is not a git repository yet.
  echo         Run setup-windows.bat first ^(once^).
  echo.
  pause
  exit /b 1
)

for /f "tokens=*" %%r in ('git remote get-url origin 2^>nul') do set "REMOTE=%%r"
if "!REMOTE!"=="" (
  echo  [STOP] No remote configured.
  echo         Run setup-windows.bat first, or set it manually:
  echo           git remote add origin https://github.com/USER/REPO.git
  echo.
  pause
  exit /b 1
)
echo  remote: !REMOTE!
echo.

REM ---------- what changed? ----------
git add -A
git diff --cached --stat
echo.

git diff --cached --quiet 2>nul
if errorlevel 1 goto :haschanges

echo  Nothing to commit. Files are already up to date.
echo.
echo  If you meant to deploy the current state, it is already on GitHub.
echo.
pause
exit /b 0

:haschanges
set "MSG="
set /p MSG="  Commit message [update]: "
if "!MSG!"=="" set MSG=update

git -c user.email="you@example.com" -c user.name="life-digest" commit -q -m "!MSG!"
if errorlevel 1 (
  echo.
  echo  [STOP] Commit failed. See the messages above.
  echo.
  pause
  exit /b 1
)
echo  [OK]  committed
echo.

REM ---------- push ----------
echo  Pushing ...
git push -u origin main
if not errorlevel 1 goto :ok

git fetch origin main --quiet 2>nul
set "SHARED="
for /f "tokens=*" %%b in ('git merge-base HEAD origin/main 2^>nul') do set "SHARED=%%b"

echo.
echo  ------------------------------------------------------------
echo   Push rejected
echo  ------------------------------------------------------------

if not "!SHARED!"=="" goto :diverged

REM No common ancestor: this folder is a fresh copy with its own initial
REM commit, and the remote holds an older upload. Pulling cannot help -
REM every file conflicts. Replacing the remote is the correct action.
echo   This folder and the remote have UNRELATED history.
echo   This happens when a fresh zip is uploaded over an earlier one.
echo.
echo   The only workable fix is to replace the remote contents
echo   with this folder.
echo.
echo   Replaced: the old commits on GitHub.
echo   Kept    : every file in this folder.
echo.
set /p OVERWRITE="  Replace the remote contents? [y/N]: "
if /i not "!OVERWRITE!"=="y" (
  echo.
  echo  Stopped. Nothing was pushed.
  echo.
  pause
  exit /b 1
)
git push --force -u origin main
if errorlevel 1 (
  echo.
  echo  [STOP] Force push failed. Check credentials:
  echo         use a Personal Access Token, not a password.
  echo.
  pause
  exit /b 1
)
goto :ok

:diverged
REM Shared history, remote just ahead - a normal rebase works here.
echo   The remote has commits this folder does not have.
echo   Usually means cover.txt or another file was edited on GitHub.
echo.
set /p PULLFIRST="  Pull those changes in first and retry? [Y/n]: "
if /i "!PULLFIRST!"=="n" (
  echo.
  echo  Stopped. Nothing was pushed.
  echo.
  pause
  exit /b 1
)

git pull --rebase --autostash origin main
if errorlevel 1 (
  echo.
  echo  [STOP] Pull hit a real conflict.
  echo         Resolve it manually, then push again.
  echo.
  pause
  exit /b 1
)

git push -u origin main
if errorlevel 1 (
  echo.
  echo  [STOP] Push still failing. Check credentials:
  echo         use a Personal Access Token, not a password.
  echo.
  pause
  exit /b 1
)

:ok
echo.
echo ============================================================
echo  Pushed
echo ============================================================
echo.
echo  !REMOTE!
echo.
echo  To run the digest now:
echo    Actions tab ^> "LIFE ^& Weekend Digest" ^> Run workflow
echo.
pause
endlocal
