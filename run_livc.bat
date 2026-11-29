@echo off
cd /d "%~dp0"
echo Starting Console LIVC Smart Studio...

:: 1. Start Backend (Top Level)
echo [1/2] Launching Backend Server (Port 8000)...
start "LIVC Backend" cmd /k "python -m uvicorn src.server.app:app --host 127.0.0.1 --port 8000"

:: 2. Start Frontend
echo [2/2] Launching Frontend Dashboard (Port 5173)...
cd src\web
start "LIVC Frontend" cmd /k "npm run dev"

echo.
echo Done! Please wait a few seconds for servers to boot.
echo Access the UI at: http://127.0.0.1:5173
echo.
pause
