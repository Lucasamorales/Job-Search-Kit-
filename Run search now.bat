@echo off
rem Runs the daily search right now, in this window. Add --dry-run for a practice run.
cd /d "%~dp0"
set /p MODE="Practice run only (search and score, no drafts)? [Y/n] "
if /i "%MODE%"=="n" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scriptsun-daily.ps1"
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scriptsun-daily.ps1" -DryRun
)
echo.
echo The report is in the newest file in runs\logs\r
pause
