#!/usr/bin/env bash
# Start the RAG chatbot: backend (FastAPI) + frontend (Vite) together.
# The frontend proxies /api to the backend, so only the frontend port
# needs to be exposed for a complete preview.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_PORT="${RAG_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

PYTHON_BIN="${ROOT}/.venv/bin/python"

start_backend() {
  echo "[start.sh] Starting backend on port ${BACKEND_PORT} ..."
  cd "${ROOT}/backend"
  RAG_PORT="${BACKEND_PORT}" "${PYTHON_BIN}" -m uvicorn app.main:app --host 0.0.0.0 --port "${BACKEND_PORT}" &
  BACKEND_PID=$!
}

start_frontend() {
  echo "[start.sh] Starting frontend on port ${FRONTEND_PORT} ..."
  cd "${ROOT}/frontend"
  if [ ! -d node_modules ]; then
    echo "[start.sh] Installing frontend dependencies ..."
    npm install --no-audit --no-fund
  fi
  VITE_FRONTEND_PORT="${FRONTEND_PORT}" npm run dev -- --port "${FRONTEND_PORT}" &
  FRONTEND_PID=$!
}

cleanup() {
  echo "[start.sh] Shutting down ..."
  kill "${BACKEND_PID:-}" "${FRONTEND_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

start_backend
start_frontend

wait
