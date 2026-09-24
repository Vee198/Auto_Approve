@echo off
rem ============================================================================
rem  Auto Approve Odoo - one icon that always does the right thing (19/09/2026)
rem
rem  Why this file exists: the Desktop shortcut used to point straight at
rem  RUN.bat, so every click started ANOTHER copy of the bot (or did nothing if
rem  the shortcut path was stale). Now:
rem     server already running -> just open the page in the default browser
rem     server not running     -> start RUN.bat as usual
rem
rem  ASCII only on purpose - Thai text in a .bat breaks on the cp874 console.
rem ============================================================================
cd /d "%~dp0"
title Auto Approve Odoo - launcher

set "PORT=8765"
if exist "config.yaml" (
  for /f "tokens=2 delims=: " %%a in ('findstr /b /c:"ui_port:" config.yaml') do set "PORT=%%a"
)

rem is the bot already up? /api/meta answers only when the server is ready
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'http://127.0.0.1:%PORT%/api/meta' -TimeoutSec 3 -UseBasicParsing | Out-Null; exit 0 } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 (
  echo [open] Auto Approve is already running - opening the page ...
  start "" "http://127.0.0.1:%PORT%/"
  exit /b 0
)

echo [open] Auto Approve is not running yet - starting it ...
start "Auto Approve Odoo" "%~dp0RUN.bat"
exit /b 0
