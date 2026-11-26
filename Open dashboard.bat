@echo off
rem Opens the Job Search Kit dashboard in your browser. Keep this window open while you use it.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ". .\scripts\common.ps1; Refresh-Path; $p = Find-KitPython (Get-Location).Path; if (-not $p) { Write-Host \"Python is not installed yet. Run Install.bat first.\"; exit 1 }; & $p -m app %*"
pause
