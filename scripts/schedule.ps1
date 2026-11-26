# Creates (or updates) the Windows scheduled task that runs the daily search.
#   -Remove   delete the scheduled task
param([switch]$Remove)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "common.ps1")
$TaskName = "Job Search Kit - daily run"

if ($Remove) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "The daily run is no longer scheduled."
    exit 0
}

$python = Find-Program "python"
if (-not $python) { Write-Host "Python not found. Run Install.bat first." -ForegroundColor Red; exit 1 }
$cfgJson = & $python (Join-Path $Root "tools\pipeline.py") config show 2>&1
if ($LASTEXITCODE -ne 0) { Write-Host "Settings problem: $cfgJson" -ForegroundColor Red; Write-Host "Run /setup in Claude first."; exit 2 }
$cfg = $cfgJson | Out-String | ConvertFrom-Json
$time = [datetime]::ParseExact($cfg.run.time, "HH:mm", $null)
$limit = New-TimeSpan -Minutes ([int]$cfg.run.timeout_minutes + 15)

$script = Join-Path $PSScriptRoot "run-daily.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -Daily -At $time
# StartWhenAvailable: if the computer was off or asleep at that time, run as soon as it is back.
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit $limit -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
# Runs as you, only while you are signed in (no password is stored).
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
    -Description "Searches job sites, scores postings and prepares CVs and cover letters (Job Search Kit). Never sends anything." -Force | Out-Null

Write-Host "Scheduled: every day at $($cfg.run.time) (mode: $($cfg.run.mode))." -ForegroundColor Green
Write-Host "If the computer is off at that time, it runs as soon as you next sign in."
Write-Host "Logs: $Root\runs\logs   To stop it: double-click 'Schedule daily run.bat' and choose Remove, or run scripts\schedule.ps1 -Remove"
