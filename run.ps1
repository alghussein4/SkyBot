# SkyBot launcher — run from X:\SkyBot
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot "SkyBotVenv\Scripts\python.exe"

if (-not (Test-Path "data\index\chunks.jsonl")) {
    Write-Host "No index found - running ingestion first (one-time)..." -ForegroundColor Yellow
    & $py -m app.ingest
}

Write-Host "Starting SkyBot on http://localhost:8977 ..." -ForegroundColor Green
& $py -m uvicorn app.server:app --host 127.0.0.1 --port 8977
