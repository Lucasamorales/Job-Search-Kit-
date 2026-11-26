@echo off
rem Turns the daily run on (or off) in Windows Task Scheduler.
cd /d "%~dp0"
set /p ACT="Type S to schedule the daily run, or R to remove it: "
if /i "%ACT%"=="R" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\schedule.ps1" -Remove
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\schedule.ps1"
)
echo.
pause
