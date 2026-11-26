@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Usage depuis PowerShell : & ".\installer_bilikiflight.cmd" "D:\projects\BilikiFlight"
rem Sans argument, le dossier courant puis le dossier du script sont examines.
if not "%~1"=="" (
    cd /d "%~1" || exit /b 1
) else (
    if not exist "backend\app\nuitee.py" cd /d "%~dp0"
)
if not exist "backend\app\nuitee.py" goto wrong_project
if not exist "backend\requirements.txt" goto wrong_project
if not exist "frontend\package-lock.json" goto wrong_project
set "PROJECT=%CD%"

rem Utiliser un Python deja installe, de preference la version testee pour le projet.
call :find_python
if errorlevel 1 (
    echo Installation de Python 3.12...
    where winget.exe >nul 2>&1 || goto missing_python
    winget install --id Python.Python.3.12 --exact --source winget || goto missing_python
    call :find_python
    if errorlevel 1 goto missing_python
)
call :find_node
if errorlevel 1 (
    echo Installation de Node.js LTS et npm...
    where winget.exe >nul 2>&1 || goto missing_node
    winget install --id OpenJS.NodeJS.LTS --exact --source winget || goto missing_node
    call :find_node
    if errorlevel 1 goto missing_node
)

echo [1/4] Environnement Python et dependances du backend
cd /d "%PROJECT%\backend" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    "%PYEXE%" %PYOPT% -m venv .venv || exit /b 1
)
set "VENV_PY=%CD%\.venv\Scripts\python.exe"
"%VENV_PY%" -c "import sys; assert sys.version_info >= (3,11) and sys.prefix != sys.base_prefix, 'Environnement Python incompatible'" || exit /b 1
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt || exit /b 1

echo [2/4] Configuration locale et migrations de la base
"%VENV_PY%" bootstrap.py || exit /b 1
"%VENV_PY%" -m alembic upgrade head || exit /b 1

echo [3/4] Installation du frontend depuis package-lock.json
cd /d "%PROJECT%\frontend" || exit /b 1
call npm.cmd ci --no-audit --no-fund || exit /b 1

echo [4/4] Compilation du frontend
call npm.cmd run build || exit /b 1
cd /d "%PROJECT%"
echo Installation terminee. Renseignez NUITEE_API_KEY dans backend\.env.
echo Pour demarrer les deux services, executez .\start.cmd depuis "%PROJECT%".
exit /b 0

:find_python
set "PYOPT="
if exist "backend\.venv\Scripts\python.exe" (
    set "PYEXE=%PROJECT%\backend\.venv\Scripts\python.exe"
    "backend\.venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1 && exit /b 0
)
set "PYEXE=py"
set "PYOPT=-3.12"
py -3.12 -c "import sys" >nul 2>&1 && exit /b 0
set "PYOPT=-3.11"
py -3.11 -c "import sys" >nul 2>&1 && exit /b 0
set "PYOPT="
for %%P in ("%LocalAppData%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe") do (
    if exist "%%~P" (
        set "PYEXE=%%~P"
        exit /b 0
    )
)
set "PYEXE=py"
set "PYOPT=-3"
py -3 -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1 && exit /b 0
set "PYOPT="
set "PYEXE=python"
python -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
exit /b %errorlevel%

:find_node
node -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit(+(a<22||(a===22&&b<12)))" >nul 2>&1
if not errorlevel 1 (
    call npm.cmd --version >nul 2>&1 && exit /b 0
)
if not exist "%ProgramFiles%\nodejs\node.exe" exit /b 1
set "PATH=%ProgramFiles%\nodejs;%PATH%"
node -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit(+(a<22||(a===22&&b<12)))" >nul 2>&1 || exit /b 1
call npm.cmd --version >nul 2>&1
exit /b %errorlevel%

:wrong_project
echo Dossier BilikiFlight introuvable. Indiquez le dossier extrait contenant backend et frontend.
exit /b 1
:missing_python
echo Installez Python 3.12, ouvrez un nouveau terminal et relancez ce script.
exit /b 1
:missing_node
echo Installez Node.js LTS avec npm, ouvrez un nouveau terminal et relancez ce script.
exit /b 1
