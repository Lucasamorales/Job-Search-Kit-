@echo off
rem Installs everything the Job Search Kit needs. Safe to run again.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install.ps1" %*
echo.
pause
