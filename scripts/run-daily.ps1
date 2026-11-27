# Runs one daily search with Claude Code, unattended, and writes a log to runs\logs\.
# Used by the Windows scheduled task (the app's "Start every day") and by the app's "Run a test search".
#   -DryRun   practice run: search and score only
param([switch]$DryRun)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
. (Join-Path $PSScriptRoot "common.ps1")
Refresh-Path

$logDir = Join-Path $Root "runs\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stamp = Get-Date -Format "yyyy-MM-dd-HHmm"
$log = Join-Path $logDir "$stamp.log"
function Log($text) { $line = "$(Get-Date -Format 'HH:mm:ss') $text"; Add-Content -Path $log -Value $line -Encoding UTF8; Write-Host $line }

$python = Find-KitPython $Root
$claude = Find-Program "claude"
if (-not $python -or -not $claude) { Log "Python or Claude Code not found. Run Install.bat."; exit 1 }

$cfgJson = & $python (Join-Path $Root "tools\pipeline.py") config show 2>&1
if ($LASTEXITCODE -ne 0) { Log "Settings problem: $cfgJson"; Log "Open Claude in this folder and run /setup or /doctor."; exit 2 }
$cfg = $cfgJson | Out-String | ConvertFrom-Json

$prompt = "/daily-run"
if ($DryRun) { $prompt = "/daily-run --dry-run" }
# Start-Process joins arguments with spaces and does not quote them, so quote the prompt here.
$claudeArgs = "-p `"$prompt`" --permission-mode $($cfg.run.permission_mode) --output-format text"
if ($cfg.run.max_budget_usd) { $claudeArgs += " --max-budget-usd $($cfg.run.max_budget_usd)" }
$timeoutMin = [int]$cfg.run.timeout_minutes

Log "Starting: claude $prompt (mode $($cfg.run.mode), timeout $timeoutMin min)"
$out = Join-Path $logDir "$stamp.out.txt"
$err = Join-Path $logDir "$stamp.err.txt"
$empty = Join-Path $logDir "empty-input.txt"
Set-Content -Path $empty -Value "" -Encoding ASCII
$proc = Start-Process -FilePath $claude -ArgumentList $claudeArgs -WorkingDirectory $Root -NoNewWindow -PassThru `
    -RedirectStandardOutput $out -RedirectStandardError $err -RedirectStandardInput $empty
# Windows PowerShell only reports ExitCode for a redirected process if its handle was opened while it ran.
$null = $proc.Handle
if (-not $proc.WaitForExit($timeoutMin * 60 * 1000)) {
    Log "Stopped: the run took longer than $timeoutMin minutes."
    try { $proc.Kill() } catch { Log "Could not stop the Claude process: $($_.Exception.Message)" }
    & $python (Join-Path $Root "tools\pipeline.py") run finish --status failed --summary '{"reason": "timeout"}' 2>$null | Out-Null
    exit 3
}
$code = $proc.ExitCode
Get-Content $out -Encoding UTF8 -ErrorAction SilentlyContinue | Add-Content -Path $log -Encoding UTF8
Get-Content $err -Encoding UTF8 -ErrorAction SilentlyContinue | Add-Content -Path $log -Encoding UTF8
Remove-Item $out, $err -ErrorAction SilentlyContinue

if ($code -ne 0) {
    Log "Claude Code exited with code $code (for example: signed out, usage limit reached, or no internet)."
    # Close the run record if /daily-run never got to it, so the next run reports it.
    & $python (Join-Path $Root "tools\pipeline.py") run finish --status failed --summary "{`"exit_code`": $code}" 2>$null | Out-Null
} else {
    Log "Finished."
}

# Keep the last 60 logs.
Get-ChildItem $logDir -Filter "*.log" | Sort-Object Name -Descending | Select-Object -Skip 60 | Remove-Item -ErrorAction SilentlyContinue
exit $code
