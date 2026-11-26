#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
(cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python bootstrap.py)
(cd frontend && npm ci --no-audit --no-fund)
(cd backend && exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
backend_pid=$!
trap 'kill "$backend_pid" 2>/dev/null || true' EXIT
(cd frontend && npm run dev)
