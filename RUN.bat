@echo off
cd /d "%~dp0"
title Auto Approve Odoo

if not exist ".venv\Scripts\python.exe" (
  echo [setup] First run: creating virtual environment ...
  py -3 -m venv .venv 2>nul || python -m venv .venv
  if errorlevel 1 ( echo Python 3 not found - please install Python 3.10+ first & pause & exit /b 1 )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if not exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" if not exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" ".venv\Scripts\python.exe" -m playwright install chromium
  echo [setup] Done.
)

rem update packages when requirements.txt changed (fast no-op when already satisfied; ignored if offline)
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt 2>nul

if not exist ".env" (
  echo [info] No .env found - you will log in manually in the browser window ^(session is remembered^).
)

rem make local/portable node visible to this session
if exist "%~dp0node_modules\.bin" set "PATH=%~dp0node_modules\.bin;%PATH%"
if exist "%USERPROFILE%\Desktop\tools\node\node.exe" set "PATH=%USERPROFILE%\Desktop\tools\node;%PATH%"

if /i "%~1"=="cf-setup" (
  where node >nul 2>nul || ( echo Node.js not found. Install from https://nodejs.org ^(LTS, Windows Installer^) or unzip the portable build to %USERPROFILE%\Desktop\tools\node & pause & exit /b 1 )
  echo [cf-setup] node version: & node -v
  echo [cf-setup] installing wrangler into this project ^(node_modules^) ...
  call npm install --no-audit --no-fund --no-save wrangler
  echo [cf-setup] login to Cloudflare ^(a browser window will open^) ...
  call npx wrangler login
  call npx wrangler whoami
  echo [cf-setup] done. Now run: RUN.bat dashboard   ^(or press Publish in the app^)
  pause
  exit /b
)

if /i "%~1"=="dashboard" (
  echo [dashboard] step 1/2 - building page from logs ...
  ".venv\Scripts\python.exe" -m dashboard.build
  if errorlevel 1 ( echo [dashboard] BUILD FAILED - send the message above to Claude & pause & exit /b 1 )
  where node >nul 2>nul || ( echo [dashboard] Node.js not found - run: RUN.bat cf-setup & pause & exit /b 1 )
  echo.
  echo [dashboard] step 2/2 - uploading to Cloudflare Pages ...
  ".venv\Scripts\python.exe" -m dashboard.deploy_cf
  pause
  exit /b
)

".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
