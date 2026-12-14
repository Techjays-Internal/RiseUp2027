# One-time setup on Windows:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
#
# Why not plain `uv sync`? On machines with Windows Smart App Control, the small
# launcher that uv puts in .venv\Scripts\python.exe is blocked ("An Application
# Control policy has blocked this file"). A venv made by Python's own `venv`
# module works, and uv happily installs into it. See DECISIONS.md (2026-12-03).

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$venvPython = ".venv\Scripts\python.exe"
$venvOk = $false
if (Test-Path $venvPython) {
    try { & $venvPython -c "pass" 2>$null; $venvOk = ($LASTEXITCODE -eq 0) } catch { $venvOk = $false }
}
if (-not $venvOk) {
    if (Test-Path .venv) { Remove-Item -Recurse -Force .venv }
    uv python install 3.12
    $basePython = (uv python find 3.12).Trim()
    Write-Host "Creating .venv with $basePython -m venv"
    & $basePython -m venv .venv
}

uv sync --all-groups
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env from .env.example" }
uv run python -m support_agent seed
uv run python -m support_agent health
