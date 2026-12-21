#!/usr/bin/env bash
set -euo pipefail

echo "=== AgroBot OS V1 Installer (Raspberry Pi 5 ARM64) ==="
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

if [ ! -f "$ROOT_DIR/.env" ]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
  echo "Created .env from .env.example (edit AGROBOT_SIMULATION_MODE=false for hardware)"
fi

python3 -m venv "$ROOT_DIR/.venv"
"$ROOT_DIR/.venv/bin/python" -m pip install --upgrade pip
"$ROOT_DIR/.venv/bin/python" -m pip install -r "$ROOT_DIR/backend/requirements.txt"

if command -v npm >/dev/null 2>&1; then
  echo "Building React frontend..."
  (cd "$ROOT_DIR/frontend" && npm install && npm run build)
else
  echo "WARNING: npm not found. Ensure frontend/dist is pre-built before starting."
fi

echo "Done. Start with ./start.sh or install deployment/agrobot.service as a systemd unit."
