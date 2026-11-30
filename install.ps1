# Installs bootcamp-submit.exe for the current user (Windows), then runs
# `bootcamp-submit check`. Double-click install.cmd, or run:
#   powershell -ExecutionPolicy Bypass -File .\install.ps1
$ErrorActionPreference = 'Stop'

$src = Join-Path $PSScriptRoot 'bootcamp-submit.exe'
if (-not (Test-Path $src)) {
    Write-Host "Can't find bootcamp-submit.exe next to this script. Unzip the download first (right-click > Extract All)."
    exit 1
}

$destDir = Join-Path $env:USERPROFILE '.local\bin'
New-Item -ItemType Directory -Force -Path $destDir | Out-Null
$exe = Join-Path $destDir 'bootcamp-submit.exe'
Copy-Item -Force -Path $src -Destination $exe
# Remove the "downloaded from the internet" mark so Windows doesn't block it.
Unblock-File -Path $exe
Write-Host "Installed $exe"

# Add the folder to the user PATH (Claude Code's installer uses it too).
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$parts = @()
if ($userPath) { $parts = $userPath -split ';' | Where-Object { $_ -ne '' } }
if (-not ($parts -contains $destDir)) {
    [Environment]::SetEnvironmentVariable('Path', (($parts + $destDir) -join ';'), 'User')
    Write-Host "Added $destDir to your PATH. Open a new terminal window before running bootcamp-submit yourself."
}
$env:Path = "$destDir;$env:Path"

Write-Host ''
& $exe --version
Write-Host ''
Write-Host 'Checking that this computer is ready to submit...'
Write-Host ''
& $exe check
