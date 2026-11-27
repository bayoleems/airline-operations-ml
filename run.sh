#!/usr/bin/env bash
# One command to run the project locally: installs dependencies, builds the UI, starts the server.
# Needs Python 3.11+ and Node 18+. Open http://localhost:8008 when it says "Uvicorn running".
set -euo pipefail
cd "$(dirname "$0")/ba-ml-cases"

PY=${PYTHON:-python3}
if [ ! -x .venv/bin/python ]; then
  echo "→ Creating Python virtual environment"
  "$PY" -m venv .venv
fi
echo "→ Installing Python packages"
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt

if [ ! -f artifacts/p1/results.joblib ]; then
  echo "→ Training models (about 2 minutes)"
  .venv/bin/python run_all.py
fi

echo "→ Building the web UI"
(cd web && npm ci --no-fund --no-audit --loglevel=error && npm run build --silent)

PORT=${PORT:-8008}
echo "→ Starting on http://localhost:${PORT}"
exec .venv/bin/uvicorn api.server:app --port "${PORT}"
