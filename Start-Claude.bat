@echo off
rem Opens Claude Code in this folder. The first time: sign in, then answer YES to "trust this folder".
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ". .\scripts\common.ps1; Refresh-Path; $c = Find-Program claude; if (-not $c) { Write-Host \"Claude Code is not installed yet. Run Install.bat first.\"; exit 1 }; & $c"
pause
