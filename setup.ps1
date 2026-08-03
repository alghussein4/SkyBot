# SkyBot first-time setup.
#   1. creates the SkyBotVenv virtual environment
#   2. installs dependencies
#   3. builds the document index (if the documentation folder is available)
#   4. puts a SkyBot shortcut on the Desktop
#
# Usage:   .\setup.ps1                 (uses the default docs folder)
#          .\setup.ps1 -DocsDir "D:\Docs"
param(
    [string]$DocsDir = "X:\SkyTech"
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root
$py = Join-Path $root "SkyBotVenv\Scripts\python.exe"

Write-Host "SkyBot setup" -ForegroundColor Cyan
Write-Host "============" -ForegroundColor Cyan

# --- 1. virtual environment -------------------------------------------------
if (-not (Test-Path $py)) {
    Write-Host "`n[1/5] Creating virtual environment (SkyBotVenv)..." -ForegroundColor Yellow
    $python = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $python) { $python = (Get-Command py -ErrorAction SilentlyContinue).Source }
    if (-not $python) {
        Write-Host "Python was not found. Install Python 3.11+ from https://python.org first." -ForegroundColor Red
        exit 1
    }
    & $python -m venv (Join-Path $root "SkyBotVenv")
} else {
    Write-Host "`n[1/5] Virtual environment already exists - skipping." -ForegroundColor Green
}

# --- 2. dependencies --------------------------------------------------------
Write-Host "`n[2/5] Installing dependencies..." -ForegroundColor Yellow
& $py -m pip install --upgrade pip --quiet --disable-pip-version-check
& $py -m pip install -r (Join-Path $root "requirements.txt") --quiet --disable-pip-version-check
Write-Host "Dependencies installed." -ForegroundColor Green

# --- 3. search models -------------------------------------------------------
# Both are fetched here, once, so the first question is not delayed by a
# surprise download. Without them SkyBot still works using keyword search, so a
# failure here is a warning rather than an error.
Write-Host "`n[3/5] Fetching the search models (about 210 MB, one time)..." -ForegroundColor Yellow
& $py -c "from app import embeddings, rerank; print('  semantic search :', embeddings.status()); print('  reranking model :', rerank.status())"
if ($LASTEXITCODE -ne 0) {
    Write-Host "  Could not prepare the search models - SkyBot will use keyword search only." -ForegroundColor Red
}

# --- 3. document index ------------------------------------------------------
Write-Host "`n[4/5] Building the document index..." -ForegroundColor Yellow
if (Test-Path (Join-Path $root "data\index\chunks.jsonl")) {
    Write-Host "Index already exists - skipping. (Delete data\index to rebuild.)" -ForegroundColor Green
} elseif (Test-Path $DocsDir) {
    $env:SKYBOT_DOCS_DIR = $DocsDir
    & $py -m app.ingest
} else {
    Write-Host "Documentation folder not found: $DocsDir" -ForegroundColor Red
    Write-Host "SkyBot will still run, but with an empty index. Re-run with:" -ForegroundColor Red
    Write-Host "    .\setup.ps1 -DocsDir ""<path to your documents>""" -ForegroundColor Red
}

# --- 4. desktop shortcut ----------------------------------------------------
Write-Host "`n[5/5] Creating the Desktop shortcut..." -ForegroundColor Yellow
$desktop = [Environment]::GetFolderPath('Desktop')
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path $desktop "SkyBot.lnk"))
$lnk.TargetPath       = "$env:SystemRoot\System32\wscript.exe"
$lnk.Arguments        = """$(Join-Path $root 'SkyBot.vbs')"""
$lnk.WorkingDirectory = $root
$lnk.IconLocation     = "$(Join-Path $root 'skybot.ico'),0"
$lnk.Description      = "SkyBot - SAP Business One Assistant"
$lnk.Save()
Write-Host "Shortcut created on the Desktop." -ForegroundColor Green

Write-Host "`nSetup complete." -ForegroundColor Cyan
Write-Host "Double-click the SkyBot icon on your Desktop to start."
Write-Host "On first launch SkyBot will ask for a free AI key - see the README."
