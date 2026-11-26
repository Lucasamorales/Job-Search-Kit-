# Shared helpers for the Job Search Kit scripts. Dot-source it: . "$PSScriptRoot\common.ps1"

function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machine;$user"
    foreach ($dir in Get-ExtraDirs) { if ($env:Path -notlike "*$dir*") { $env:Path = "$dir;$env:Path" } }
}

function Get-ExtraDirs {
    # Places installers put programs without adding them to PATH.
    $dirs = @()
    $local = $env:LOCALAPPDATA
    $bun = Get-ChildItem -Path "$local\Microsoft\WinGet\Packages" -Filter "bun.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($bun) { $dirs += $bun.DirectoryName }
    foreach ($d in @("$env:USERPROFILE\.bun\bin", "$local\Programs\MiKTeX\miktex\bin\x64", "$env:ProgramFiles\MiKTeX\miktex\bin\x64",
                     "$env:USERPROFILE\.local\bin", "$env:APPDATA\npm", "$local\Programs\Python\Python312", "$local\Programs\Python\Python312\Scripts")) {
        if (Test-Path $d) { $dirs += $d }
    }
    return $dirs
}

function Find-Program($name) {
    Refresh-Path
    $cmd = Get-Command $name -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike "*WindowsApps*" } | Select-Object -First 1
    if ($cmd) { return $cmd.Source }
    return $null
}

function Find-KitPython($root) {
    # A developer checkout has its own virtual environment; an installed copy uses the Python Install.bat set up.
    $venv = Join-Path $root ".venv\Scripts\python.exe"
    if (Test-Path $venv) { return $venv }
    return Find-Program "python"
}
