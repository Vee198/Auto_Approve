@echo off
cd /d "%~dp0"
set "PLAYWRIGHT_NODEJS_PATH=C:\Program Files\nodejs\node.exe"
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

rem 30/09/2026: removed "cf-setup" and "dashboard" (Cloudflare Pages) - company data must stay inside the company.
rem The Demand Planning Dashboard now runs on this PC. If it is not running yet, start it (minimized, no browser).
set "DPBAT=%~dp0..\..\Demand_Planning_Dashbaord\Demand_Planning\demand-planning-dashboard\dp\Start-Dashboard.bat"
if exist "%DPBAT%" (
  powershell -NoProfile -Command "try{(New-Object Net.Sockets.TcpClient).Connect('127.0.0.1',8787);exit 0}catch{exit 1}" >nul 2>nul
  if errorlevel 1 (
    echo [dp] starting Demand Planning Dashboard ...
    start "DP Dashboard" /min cmd /c ""%DPBAT%" nobrowser"
  )
)

".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
