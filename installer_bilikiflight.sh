#!/usr/bin/env bash
# Bash Linux, macOS ou Git Bash sous Windows.
set -euo pipefail
fail() { printf 'Erreur : %s\n' "$*" >&2; exit 1; }

project=${1:-"$PWD"}
if [[ $# -eq 0 && ! -f "$project/backend/app/nuitee.py" ]]; then
    project=$(dirname -- "${BASH_SOURCE[0]}")
fi
cd -- "$project" || exit 1
project=$PWD
[[ -f backend/app/nuitee.py && -f backend/requirements.txt && -f frontend/package-lock.json ]] ||
    fail "Indiquez le dossier extrait de BilikiFlight qui contient backend et frontend."
windows=false
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) windows=true ;; esac
if "$windows"; then
    venv_py='.venv/Scripts/python.exe'
    npm_bin=npm.cmd
else
    venv_py='.venv/bin/python'
    npm_bin=npm
fi
command -v node >/dev/null && command -v "$npm_bin" >/dev/null ||
    fail "Installez Node.js LTS avec npm puis relancez le script."
node -e "const [a,b]=process.versions.node.split('.').map(Number); process.exit(+(a<22||(a===22&&b<12)))" ||
    fail "Node.js 22.12 ou plus recent est requis."

cd -- "$project/backend"
printf '\n[1/4] Environnement Python et dependances du backend\n'
if [[ ! -x "$venv_py" ]]; then
    python_cmd=()
    if "$windows" && command -v py >/dev/null && py -3.12 -c 'import sys' >/dev/null 2>&1; then
        python_cmd=(py -3.12)
    else
        for candidate in python3.12 python3.11 python3 python; do
            if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3,11))' >/dev/null 2>&1; then
                python_cmd=("$candidate")
                break
            fi
        done
    fi
    [[ ${#python_cmd[@]} -gt 0 ]] || fail "Installez Python 3.12 avec le module venv."
    "${python_cmd[@]}" -m venv .venv
fi
"$venv_py" -c "import sys; assert sys.version_info >= (3,11) and sys.prefix != sys.base_prefix, 'Environnement Python incompatible'"
"$venv_py" -m pip install --disable-pip-version-check -r requirements.txt

printf '\n[2/4] Configuration locale et migrations de la base\n'
"$venv_py" bootstrap.py
"$venv_py" -m alembic upgrade head

cd -- "$project/frontend"
printf '\n[3/4] Installation du frontend depuis package-lock.json\n'
"$npm_bin" ci --no-audit --no-fund
printf '\n[4/4] Compilation du frontend\n'
"$npm_bin" run build
printf '\nInstallation terminee. Renseignez NUITEE_API_KEY dans backend/.env.\n'
if "$windows"; then
    printf 'Demarrage depuis le dossier du projet, dans PowerShell : .\\start.cmd\n'
else
    printf 'Demarrage dans deux terminaux depuis le dossier du projet :\n'
    printf '  cd backend && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000\n'
    printf '  cd frontend && npm run dev\n'
fi
