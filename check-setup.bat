@echo off
REM LIFE ^& weekend magazine - setup check
REM Double-click this file, or run it from a command prompt.
REM It changes nothing. It only reports what is present.

echo ----------------------------------------------
echo  LIFE ^& setup check
echo ----------------------------------------------
echo.
echo  If Korean text shows as ????? the console codepage is wrong.
echo  Use:  python check-setup.py   ^(same checks^)
echo.
echo  current folder:
cd
echo.

if exist life_digest.py (
  echo  [OK]   life_digest.py
) else (
  echo  [MISS] life_digest.py    ^<- wrong folder
  echo         The address bar should end with the repo folder name.
  goto :done
)

if exist .github\workflows\weekend-digest.yml (
  echo  [OK]   .github\workflows\weekend-digest.yml
) else (
  echo  [MISS] .github\workflows\weekend-digest.yml
  echo         Dotfolders were skipped. See SETUP.md
)

if exist assets\fonts\NanumMyeongjo-Regular.woff2 (
  echo  [OK]   assets\fonts\  ^(Korean font^)
) else (
  echo  [MISS] assets\fonts\  ^<- cover text shows as boxes
)

if exist cover.txt (
  echo  [OK]   cover.txt
) else (
  echo  [none] cover.txt  ^(optional^)
)

if exist .git (
  echo  [OK]   .git  ^(already a repo^)
) else (
  echo  [none] .git  ^(push script creates it^)
)

echo.
where git >nul 2>nul
if errorlevel 1 (
  echo  [MISS] git  ^<- https://git-scm.com/download/win
) else (
  for /f "tokens=*" %%v in ('git --version') do echo  [OK]   %%v
)

echo.
echo ----------------------------------------------
echo  next:  bash push-to-github.sh your-username
echo  "not a git repository" means git init has not run yet.
echo ----------------------------------------------

:done
echo.
pause
