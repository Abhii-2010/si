$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[SI] Creating Python virtual environment..." -ForegroundColor Cyan
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
}

if (-not (Test-Path "frontend\dist\index.html")) {
    Write-Host "[SI] Building frontend UI..." -ForegroundColor Cyan
    Push-Location frontend
    npm install
    npm run build
    Pop-Location
}

Write-Host "[SI] Launching SI Jarvis Core at http://localhost:8000 ..." -ForegroundColor Green
Start-Process "http://localhost:8000"
.\.venv\Scripts\python.exe server.py
