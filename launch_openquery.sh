#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="."
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
PYTHON_BIN="python3"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="$(command -v python3)"
fi

APP_URL="http://localhost:3000/dashboard"
BACKEND_HEALTH="http://localhost:8000/health"
BACKEND_LOG="/tmp/openquery_backend.log"
FRONTEND_LOG="/tmp/openquery_frontend.log"

CHECK_ONLY=0
NO_BROWSER=0
for arg in "$@"; do
  case "$arg" in
    --check) CHECK_ONLY=1 ;;
    --no-browser) NO_BROWSER=1 ;;
  esac
done

port_up() {
  local url="$1"
  curl -sf -m 2 "$url" >/dev/null 2>&1
}

if [[ "$CHECK_ONLY" -eq 1 ]]; then
  [[ -x "$PYTHON_BIN" ]] || { echo "Missing python3"; exit 1; }
  command -v node >/dev/null 2>&1 || { echo "Missing node"; exit 1; }
  command -v npm >/dev/null 2>&1 || { echo "Missing npm"; exit 1; }
  [[ -d "$BACKEND_DIR/app" ]] || { echo "Missing backend/app"; exit 1; }
  [[ -d "$FRONTEND_DIR/src" ]] || { echo "Missing frontend/src"; exit 1; }
  echo "OK: python=$PYTHON_BIN node=$(node -v) backend=$BACKEND_DIR frontend=$FRONTEND_DIR"
  port_up "$BACKEND_HEALTH" && echo "Backend :8000 RUNNING" || echo "Backend :8000 STOPPED"
  port_up "$APP_URL" && echo "Frontend :3000 RUNNING" || echo "Frontend :3000 STOPPED"
  exit 0
fi

if ! port_up "$BACKEND_HEALTH"; then
  echo "Starting OpenQuery Backend (:8000)..."
  (
    cd "$BACKEND_DIR"
    nohup "$PYTHON_BIN" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 >"$BACKEND_LOG" 2>&1 </dev/null &
  )
  for _ in $(seq 1 30); do
    if port_up "$BACKEND_HEALTH"; then break; fi
    sleep 0.5
  done
fi

if ! port_up "$APP_URL"; then
  echo "Starting OpenQuery Frontend (:3000)..."
  (
    cd "$FRONTEND_DIR"
    if [[ -f ".next/BUILD_ID" ]]; then
      nohup npm run start -- -p 3000 >"$FRONTEND_LOG" 2>&1 </dev/null &
    else
      nohup npm run dev -- -p 3000 >"$FRONTEND_LOG" 2>&1 </dev/null &
    fi
  )
  for _ in $(seq 1 40); do
    if port_up "$APP_URL"; then break; fi
    sleep 0.5
  done
fi

if [[ "$NO_BROWSER" -eq 0 ]]; then
  if command -v google-chrome >/dev/null 2>&1; then
    nohup google-chrome --app="$APP_URL" >/dev/null 2>&1 </dev/null &
  elif command -v chromium >/dev/null 2>&1; then
    nohup chromium --app="$APP_URL" >/dev/null 2>&1 </dev/null &
  elif command -v chromium-browser >/dev/null 2>&1; then
    nohup chromium-browser --app="$APP_URL" >/dev/null 2>&1 </dev/null &
  elif [[ -x "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe" ]]; then
    nohup "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe" --app="$APP_URL" >/dev/null 2>&1 </dev/null &
  elif command -v xdg-open >/dev/null 2>&1; then
    nohup xdg-open "$APP_URL" >/dev/null 2>&1 </dev/null &
  fi
fi

echo "OpenQuery Studio ready at $APP_URL (API: http://localhost:8000)"
