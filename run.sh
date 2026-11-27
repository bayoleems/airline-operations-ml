#!/usr/bin/env bash
# One command to run the project locally: installs dependencies, builds the web app, starts the server.
# Needs Python 3.11 or newer and Node 18 or newer. Open http://localhost:8008 when it says "Uvicorn running".
set -euo pipefail
cd "$(dirname "$0")"

PY=${PYTHON:-python3}
if [ ! -x .venv/bin/python ]; then
  echo "Creating Python virtual environment"
  "$PY" -m venv .venv
fi
echo "Installing Python packages"
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt

if [ ! -f artifacts/overbooking/results.joblib ]; then
  echo "Training models (about 2 minutes)"
  .venv/bin/python train_all.py
fi

echo "Building the web app"
(cd web && npm ci --no-fund --no-audit --loglevel=error && npm run build --silent)

PORT=${PORT:-8008}
echo "Starting on http://localhost:${PORT}"
exec .venv/bin/uvicorn api.server:app --port "${PORT}"
