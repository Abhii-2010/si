@echo off
title SI - Jarvis Personal AI
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [SI] Creating Python virtual environment...
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
)

if not exist "frontend\dist\index.html" (
    echo [SI] Building frontend UI...
    pushd frontend
    call npm install
    call npm run build
    popd
)

echo [SI] Starting SI Jarvis Core on http://localhost:8000 ...
start "" "http://localhost:8000"
.\.venv\Scripts\python.exe server.py
