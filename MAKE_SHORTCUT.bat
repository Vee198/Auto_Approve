@echo off
rem ============================================================================
rem  Creates (or repairs) the "Auto Approve" shortcut on the Desktop.
rem  Run this once. The shortcut points at OPEN.bat, not RUN.bat - see OPEN.bat.
rem  A shortcut made here has no Mark-of-the-Web, so Smart App Control lets it run.
rem  ASCII only on purpose.
rem ============================================================================
cd /d "%~dp0"
echo [shortcut] target : %~dp0OPEN.bat
rem show where the OLD icon pointed, so we know why it stopped working
powershell -NoProfile -Command "$w = New-Object -ComObject WScript.Shell; $p = Join-Path $env:USERPROFILE 'Desktop\Auto Approve.lnk'; if (Test-Path $p) { $o = $w.CreateShortcut($p); Write-Host ('[shortcut] old icon pointed at: ' + $o.TargetPath); Write-Host ('[shortcut] old start-in       : ' + $o.WorkingDirectory) } else { Write-Host '[shortcut] no old icon on Desktop' }"
powershell -NoProfile -Command "$w = New-Object -ComObject WScript.Shell; $p = Join-Path $env:USERPROFILE 'Desktop\Auto Approve.lnk'; $s = $w.CreateShortcut($p); $s.TargetPath = '%~dp0OPEN.bat'; $s.WorkingDirectory = '%~dp0'; $s.IconLocation = '%SystemRoot%\System32\SHELL32.dll,137'; $s.Description = 'Auto Approve Odoo'; $s.Save(); Write-Host ('[shortcut] created: ' + $p)"
if errorlevel 1 (
  echo [shortcut] FAILED - send this window to Claude
) else (
  echo [shortcut] Done. Delete the old icon if you still have one.
)
pause
