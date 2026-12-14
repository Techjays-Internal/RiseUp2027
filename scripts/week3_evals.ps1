# Week 3 real-model eval runs, one after another (SubAPI must already be running in another terminal).
# Run from the repo root:  powershell -ExecutionPolicy Bypass -File scripts\week3_evals.ps1
# Steps: (1) dev set at Fix 1 only (commit a6ff755, in a temporary worktree), (2) dev set x3 at HEAD (Fix 1 + Fix 2),
# (3) held-out set once, (4) judge rubric v2 on the final run. Reports land in evals\reports\.
$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$py = Join-Path $repo ".venv\Scripts\python.exe"
$vq = Join-Path $repo ".venv\Scripts\verdictiq.exe"

try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8787/health -TimeoutSec 5 | Out-Null }
catch { Write-Host "SubAPI is not running. Start it first: start SubAPI (npm start in its folder)" -ForegroundColor Red; exit 1 }

function Step($n, $text) { Write-Host "`n=== [$n/4] $text  ($(Get-Date -Format HH:mm))" -ForegroundColor Cyan }

if (-not $env:SKIP_FIX1) {
    Step 1 "Dev set after Fix 1 only (commit a6ff755)"
    $wt = Join-Path (Split-Path -Parent $repo) "vq-fix1"
    if (-not (Test-Path $wt)) { git worktree add --detach $wt a6ff755 | Out-Null }
    Push-Location $wt
    $env:PYTHONPATH = "src"
    & $py -c "import sys; from verdictiq.cli import app; sys.argv[0]='verdictiq'; app()" eval --suite dev
    Remove-Item Env:PYTHONPATH
    Get-ChildItem "evals\reports\*-dev-subapi.*" | ForEach-Object {
        Copy-Item $_.FullName (Join-Path $repo ("evals\reports\" + $_.BaseName + "-fix1" + $_.Extension)) }
    Pop-Location
}

Step 2 "Dev set x3 at HEAD (Fix 1 + Fix 2)"
& $vq eval --suite dev --repeat 3

Step 3 "Held-out set, once"
& $vq eval --suite heldout

Step 4 "Judge (rubric v2) on the latest dev run"
$last = Get-ChildItem "evals\reports\*-dev-subapi.json" | Where-Object { $_.Name -notlike "*fix1*" } |
        Sort-Object LastWriteTime | Select-Object -Last 1
& $py -m evals.run_judge $last.FullName --llm subapi --rubric v2

Write-Host "`nAll done at $(Get-Date -Format HH:mm). Tell Claude: runs finished." -ForegroundColor Green
