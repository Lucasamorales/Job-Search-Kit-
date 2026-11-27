# Job Search Kit installer for Windows 10/11.
# Safe to run again: it skips anything already installed.
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1            install what is missing
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -CheckOnly report only, change nothing
#   ... -FromInstaller   run by JobSearchKit-Setup.exe: no shortcut, no launch, exit 2 if anything is missing
param([switch]$CheckOnly, [switch]$FromInstaller)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
. (Join-Path $PSScriptRoot "common.ps1")

function Say($text, $color = "Gray") { Write-Host $text -ForegroundColor $color }
# What could not be installed this time; the setup program only opens the app when this stays empty.
$Missing = @()
function Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }

Say "Job Search Kit setup" "White"
Say "Folder: $Root"
if ($CheckOnly) { Say "Check only: nothing will be installed." "Yellow" }

$winget = Get-Command winget -ErrorAction SilentlyContinue
if (-not $winget -and -not $CheckOnly) {
    Say "The Windows package installer (winget / 'App Installer') is missing." "Red"
    Say "Install 'App Installer' from the Microsoft Store, then run Install.bat again."
    exit 1
}

function Ensure-Package($label, $exe, $wingetId, $extraArgs = @()) {
    $found = Find-Program $exe
    if ($found) { Say "[ok] $label ($found)" "Green"; return }
    if ($CheckOnly) { Say "[missing] $label" "Yellow"; return }
    Say "Installing $label ..."
    $wargs = @("install", "--id", $wingetId, "-e", "--silent", "--accept-package-agreements", "--accept-source-agreements") + $extraArgs
    & winget @wargs
    Refresh-Path
    $found = Find-Program $exe
    if ($found) { Say "[ok] $label installed" "Green" } else { Say "[!] $label may need a restart of this window to be found." "Yellow"; $script:Missing += $label }
}

Step "1/6  Programs"
Ensure-Package "Git" "git" "Git.Git"
Ensure-Package "Python 3.12" "python" "Python.Python.3.12" @("--scope", "user")
Ensure-Package "Bun (runs the job-site tools)" "bun" "Oven-sh.Bun"
Ensure-Package "MiKTeX (makes the PDF CVs and letters)" "lualatex" "MiKTeX.MiKTeX" @("--scope", "user")

Step "2/6  Claude Code"
$claude = Find-Program "claude"
if ($claude) { Say "[ok] Claude Code ($claude)" "Green" }
elseif ($CheckOnly) { Say "[missing] Claude Code" "Yellow" }
else {
    Say "Installing Claude Code with Anthropic's official installer (https://claude.ai/install.ps1) ..."
    Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
    Refresh-Path
    if (Find-Program "claude") { Say "[ok] Claude Code installed" "Green" } else { Say "[!] Close this window and run Install.bat again to finish." "Yellow"; $Missing += "Claude Code" }
}

Step "3/6  LaTeX settings"
$initexmf = Find-Program "initexmf"
if ($initexmf -and -not $CheckOnly) {
    # Let MiKTeX fetch missing LaTeX packages by itself instead of popping up a question.
    & $initexmf --set-config-value "[MPM]AutoInstall=1" 2>$null | Out-Null
    Say "[ok] MiKTeX installs missing packages automatically" "Green"
}

Step "4/6  Python packages"
$python = Find-Program "python"
if ($python) {
    if ($CheckOnly) { & $python -c "import openpyxl, yaml; print('[ok] Python packages')" }
    else {
        & $python -m pip install --user --quiet --disable-pip-version-check -r (Join-Path $Root "requirements.txt")
        if ($LASTEXITCODE -eq 0) {
            Say "[ok] Python packages" "Green"
            # The launcher starts the app with this same Python, the one that has its packages.
            New-Item -ItemType Directory -Force -Path (Join-Path $Root "runs") | Out-Null
            Set-Content -Path (Join-Path $Root "runs\python-path.txt") -Value $python -Encoding ASCII
        } else { Say "[!] The Python packages did not install." "Yellow"; $Missing += "Python packages" }
    }
} else { Say "[!] Python not found yet; close this window and run Install.bat again." "Yellow"; $Missing += "Python" }

Step "5/6  Job-site tools"
if ($python -and (Find-Program "bun") -and -not $CheckOnly) {
    & $python (Join-Path $Root "tools\install_portal_clis.py")
} elseif ($CheckOnly) { Say "(skipped in check-only mode)" }

Step "6/6  Check"
if ($python) { & $python (Join-Path $Root "tools\doctor.py") }

if ($CheckOnly) { exit 0 }

if ($FromInstaller) {
    # The setup program makes the shortcuts and opens the app itself, and only when nothing is missing.
    if ($Missing.Count) { Write-Host ""; Say "Not installed yet: $($Missing -join ', ')" "Yellow"; exit 2 }
    exit 0
}

# From here on she only uses the app, so leave a way back to it and open it.
$launcher = Join-Path $Root "Job Search Kit.exe"
if (-not (Test-Path $launcher)) { $launcher = Join-Path $Root "Open dashboard.bat" }
try {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut((Join-Path $desktop "Job Search Kit.lnk"))
    $link.TargetPath = $launcher
    $link.WorkingDirectory = $Root
    $link.Description = "Open the Job Search Kit"
    $link.Save()
    Say "[ok] 'Job Search Kit' shortcut on your desktop" "Green"
} catch {
    Say "[!] Could not add a desktop shortcut. Open the kit with 'Open dashboard.bat' instead." "Yellow"
}

Write-Host ""
Say "All installed. The Job Search Kit is opening in your browser: follow the steps on the Set up page." "White"
Say "Next time, open it from the 'Job Search Kit' shortcut on your desktop."
Start-Process -FilePath $launcher -WorkingDirectory $Root
