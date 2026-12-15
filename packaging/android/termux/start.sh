#!/usr/bin/env bash
# 启动 Android 上的本地 API 服务（供其他 App 调用）
set -euo pipefail
PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"
VENV="$PREFIX/var/mijiaapiapp/venv"
APP_DIR="$PREFIX/share/mijiaapiapp"
HOST="${MIJIA_APP_HOST:-0.0.0.0}"
PORT="${MIJIA_APP_PORT:-8787}"

termux-wake-lock 2>/dev/null || true
source "$VENV/bin/activate"
cd "$APP_DIR"
echo "MijiaApiApp -> http://127.0.0.1:${PORT}/docs"
exec python -m mijia_bridge serve --host "$HOST" --port "$PORT" --no-browser
