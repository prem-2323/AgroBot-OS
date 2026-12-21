#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR/backend"
exec "$ROOT_DIR/.venv/bin/python" -c 'import uvicorn; from config import settings; uvicorn.run("main:app", host=settings.host, port=settings.port)'
