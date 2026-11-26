@echo off
setlocal
if /i "%~1"=="backend" goto backend
if /i "%~1"=="frontend" goto frontend
start "BilikiFlight API" "%ComSpec%" /d /k call "%~f0" backend
start "BilikiFlight Web" "%ComSpec%" /d /k call "%~f0" frontend
exit /b

:backend
cd /d "%~dp0backend" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
".venv\Scripts\python.exe" bootstrap.py || exit /b 1
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
exit /b %errorlevel%

:frontend
cd /d "%~dp0frontend" || exit /b 1
if not exist "node_modules\.bin\vite.cmd" (
    call npm.cmd ci --no-audit --no-fund || exit /b 1
)
echo BilikiFlight: http://localhost:5173
call npm.cmd run dev
exit /b %errorlevel%
