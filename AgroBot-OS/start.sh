#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$ROOT_DIR/.env" ]; then
  set -a
  source "$ROOT_DIR/.env"
  set +a
fi

cd "$ROOT_DIR/backend"
exec "$ROOT_DIR/.venv/bin/uvicorn" main:app --host "${AGROBOT_HOST:-0.0.0.0}" --port "${AGROBOT_PORT:-8000}"
