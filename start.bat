@echo off
cd /d "%~dp0"

REM Prefer project venv (..\.venv), fallback to system python
set "PY=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo ============================================
echo   DataFlow Agent is starting ...
echo   Interpreter : %PY%
echo   URL         : http://127.0.0.1:8123
echo   Stop        : press Ctrl+C in this window
echo ============================================

REM Start task queue worker in background (optional, skipped if Redis unavailable)
start "" /b "%PY%" -m arq app.queue.worker.WorkerSettings >nul 2>&1

REM Open browser after 3 seconds (service will be up by then)
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8123"

REM Direct startup via main.py (binds 127.0.0.1 loopback, no proxy)
"%PY%" main.py

pause
