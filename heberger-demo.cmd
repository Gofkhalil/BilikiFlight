@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
    echo Usage: .\heberger-demo.cmd "https://votre-adresse-ngrok"
    exit /b 1
)
set "FRONTEND_ORIGIN=%~1"
if /i not "%FRONTEND_ORIGIN:~0,8%"=="https://" (
    echo Copiez l'URL publique HTTPS affichee par ngrok.
    exit /b 1
)
set "COOKIE_SECURE=true"
if not exist "backend\.venv\Scripts\python.exe" (
    echo Installez BilikiFlight avec installer_bilikiflight.cmd puis relancez.
    exit /b 1
)
pushd frontend || exit /b 1
if not exist "node_modules\.bin\vite.cmd" (
    call npm.cmd ci --include=dev --no-audit --no-fund || exit /b 1
)
call npm.cmd run build || exit /b 1
popd
cd backend || exit /b 1
".venv\Scripts\python.exe" bootstrap.py || exit /b 1
".venv\Scripts\python.exe" -m uvicorn hosted_web:app --host 127.0.0.1 --port 8080 --workers 1
exit /b %errorlevel%
