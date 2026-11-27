# Closes this kit's dashboard if it is running, the same way its "Close the app" button does.
# The installer runs it before an upgrade and when uninstalling. Safe to run when nothing is running.
$Root = Split-Path -Parent $PSScriptRoot
$Port = if ($env:JOBKIT_UI_PORT) { $env:JOBKIT_UI_PORT } else { "8765" }
$Base = "http://127.0.0.1:$Port"

try { $instance = Invoke-RestMethod "$Base/api/instance" -TimeoutSec 3 } catch { exit 0 }
# Another program, or another copy of the kit, may hold the port: only close this folder's dashboard.
if ($instance.app -ne "job-search-kit" -or $instance.root -ne (Resolve-Path $Root).Path) { exit 0 }

# The dashboard only accepts actions from its own pages, which send their Origin.
try { Invoke-WebRequest "$Base/quit" -Method Post -Headers @{ Origin = $Base } -UseBasicParsing -TimeoutSec 5 | Out-Null } catch { }
foreach ($i in 1..40) {
    try { Invoke-RestMethod "$Base/health" -TimeoutSec 1 | Out-Null } catch { exit 0 }
    Start-Sleep -Milliseconds 250
}
Write-Host "The Job Search Kit dashboard did not close; close it from its page or restart the computer."
exit 1
