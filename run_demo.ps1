# Run the demo on this machine: the local model server, then the demo page.
#   powershell -ExecutionPolicy Bypass -File run_demo.ps1
# Everything listens on 127.0.0.1 only. Close this window (or Ctrl+C) to stop both.
# Point -Model / -Server at your own files if they are somewhere else.
param(
    [string]$Model  = "D:\NSR\models\gguf\gemma-4-E2B-it-Q4_0.gguf",
    [string]$Server = "D:\NSR\models\llama.cpp\b12977\llama-server.exe",
    [int]$ModelPort = 8091,
    [int]$UiPort    = 8800,
    [switch]$NoBrowser
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path $Server)) { throw "llama-server not found at $Server" }
if (-not (Test-Path $Model))  { throw "model not found at $Model" }

function Test-Up($url) { try { (Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch { $false } }

$llm = $null
if (Test-Up "http://127.0.0.1:$ModelPort/health") {
    Write-Host "model server already running on 127.0.0.1:$ModelPort"
} else {
    Write-Host "starting model server on 127.0.0.1:$ModelPort ..."
    $llm = Start-Process $Server -ArgumentList "-m `"$Model`" --host 127.0.0.1 --port $ModelPort -c 8192 -t 8 --jinja" `
        -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 60 -and -not (Test-Up "http://127.0.0.1:$ModelPort/health"); $i++) { Start-Sleep 2 }
    if (-not (Test-Up "http://127.0.0.1:$ModelPort/health")) { Stop-Process $llm.Id -EA SilentlyContinue; throw "model server did not start" }
    Write-Host "model ready"
}

Write-Host "demo page: http://127.0.0.1:$UiPort  (Ctrl+C to stop)"
if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$UiPort" }
try {
    python -m uvicorn ui.app:app --host 127.0.0.1 --port $UiPort
} finally {
    if ($llm) { Stop-Process $llm.Id -EA SilentlyContinue; Write-Host "model server stopped" }
}
