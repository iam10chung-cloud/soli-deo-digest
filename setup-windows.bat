@echo off
REM ============================================================
REM  LIFE ^& weekend magazine - Windows setup
REM
REM  Double-click. Handles: folder check, Python check,
REM  package install, git init, and the GitHub push.
REM  Every step prints [OK] or [STOP] with a reason.
REM ============================================================
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo ============================================================
echo  LIFE ^& weekend magazine
echo ============================================================
echo.
echo  Folder:
cd
echo.

if not exist life_digest.py (
  echo  [STOP] life_digest.py is not here.
  echo         The address bar should end with the folder
  echo         that contains life_digest.py.
  echo.
  pause
  exit /b 1
)

if not exist ".github\workflows\weekend-digest.yml" (
  echo  [STOP] .github\workflows\weekend-digest.yml is missing.
  echo         Dotfolders were skipped when unzipping.
  echo         Explorer: View ^> Show ^> Hidden items
  echo         Then unzip again, overwriting.
  echo.
  pause
  exit /b 1
)
echo  [OK]  files present

where python >nul 2>nul
if errorlevel 1 (
  echo  [STOP] python is not on PATH.
  echo         https://www.python.org/downloads/
  echo         Tick "Add python.exe to PATH" during setup.
  echo.
  pause
  exit /b 1
)
for /f "tokens=*" %%v in ('python --version') do echo  [OK]  %%v

echo.
python -c "import PIL, feedparser, bs4, requests" >nul 2>nul
if not errorlevel 1 (
  echo  [OK]  packages already installed - skipping
  goto :havepackages
)
echo  Installing packages (1-2 minutes, first time only) ...
echo.
python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt
:havepackages
if errorlevel 1 (
  echo.
  echo  [STOP] Package install failed. See the messages above.
  echo.
  pause
  exit /b 1
)
echo.
echo  [OK]  packages installed

where git >nul 2>nul
if errorlevel 1 (
  echo  [STOP] git is not installed.
  echo         https://git-scm.com/download/win
  echo.
  pause
  exit /b 1
)
echo  [OK]  git found

if not exist .git (
  git init -q
  git branch -M main >nul 2>nul
  echo  [OK]  git repository created
) else (
  echo  [OK]  git repository already exists
)

git add -A
git -c user.email="you@example.com" -c user.name="setup" commit -q -m "feat: weekly weekend-magazine digest" >nul 2>nul
echo  [OK]  committed

echo.
echo ============================================================
echo  GitHub
echo ============================================================
echo.
set /p GHUSER="  GitHub username: "
if "!GHUSER!"=="" (
  echo  Skipped.
  pause
  exit /b 0
)

set /p REPONAME="  Repository name [life-weekend-digest]: "
if "!REPONAME!"=="" set REPONAME=life-weekend-digest

git remote remove origin >nul 2>nul
git remote add origin "https://github.com/!GHUSER!/!REPONAME!.git"


REM The repository name is a guess. If the account already has a repo
REM under a different name - which is common, people rename things -
REM dead-ending here is unhelpful. Ask again instead of exiting.
:askrepo
git remote remove origin >nul 2>nul
git remote add origin "https://github.com/!GHUSER!/!REPONAME!.git"

echo.
echo  Checking  github.com/!GHUSER!/!REPONAME!  ...
git ls-remote --heads origin >nul 2>nul
if not errorlevel 1 (
  echo  [OK]  repository found
  goto :dopush
)

echo.
echo  ------------------------------------------------------------
echo   github.com/!GHUSER!/!REPONAME!  was not found.
echo  ------------------------------------------------------------
echo.
echo   Two possibilities:
echo.
echo     A^) The repository has a different name.
echo        Common if you created it earlier and renamed it.
echo        Type the real name below and it will be tried again.
echo.
echo     B^) It does not exist yet.
echo        Create it, then come back:
echo          https://github.com/new
echo          Name: !REPONAME!     Private
echo          Do NOT tick "Add a README"
echo.
echo   Leave blank and press Enter to stop.
echo.
set "NEWNAME="
set /p NEWNAME="  Repository name (or blank to stop): "
if "!NEWNAME!"=="" (
  echo.
  echo  Stopped. Nothing was uploaded.
  echo.
  echo  Your work is saved in this folder and committed to git.
  echo  To finish later, run this file again.
  echo.
  pause
  exit /b 1
)
set "REPONAME=!NEWNAME!"
goto :askrepo

:dopush
echo.
echo  Pushing ...

echo.
git push -u origin main
if errorlevel 1 (
  echo.
  echo  ------------------------------------------------------------
  echo   The repository already has commit history.
  echo  ------------------------------------------------------------
  echo   This folder is a fresh copy, so the correct action is
  echo   to replace the remote history with it.
  echo.
  echo   Replaced: old commits.  Kept: every file here.
  echo.
  set /p OVERWRITE="  Overwrite the remote? [y/N]: "
  if /i "!OVERWRITE!"=="y" (
    git fetch origin main --quiet 2>nul
    git push --force -u origin main
    if errorlevel 1 (
      echo.
      echo  [STOP] Force push failed.
      echo         Usually credentials: use a Personal Access Token,
      echo         not your password.  github.com/settings/tokens
      echo.
      pause
      exit /b 1
    )
  ) else (
    echo.
    echo  Cancelled. The remote was not changed.
    echo.
    pause
    exit /b 1
  )
)

echo.
echo ============================================================
echo  Done
echo ============================================================
echo.
echo   https://github.com/!GHUSER!/!REPONAME!
echo.
echo  Next: 3 secrets
echo    Settings ^> Secrets and variables ^> Actions
echo.
echo      MAIL_ID     Gmail address
echo      MAIL_PASS   Gmail app password (16 chars)
echo      MAIL_TO     where to receive it
echo.
echo  Then: Actions tab ^> "LIFE ^& Weekend Digest" ^> Run workflow
echo        leave dry_run on for the first run.
echo.
pause
endlocal
