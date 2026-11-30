#!/usr/bin/env bash
# Run the hotel complaint agent locally.
# Starts the subAPI model gateway if it isn't running, waits for it, then runs the agent.
#
#   ./run_local.sh                    interactive: type complaints one by one
#   ./run_local.sh --guest 304 --text "No hot water"   one complaint (any run.py options)
#   ./run_local.sh --list | --reset | --resolve LKV-0105
#   ./run_local.sh evals              run the golden-set evals (live, ~5 min)
#   ./run_local.sh test               run the offline unit tests (no model calls)
#
# Settings (environment variables):
#   SUBAPI_DIR   path to your subAPI checkout (default: ../subAPI)
#   GATEWAY_URL  gateway health URL (default: http://127.0.0.1:8787/health)
set -euo pipefail

cd "$(dirname "$0")"
SUBAPI_DIR="${SUBAPI_DIR:-../subAPI}"
GATEWAY_URL="${GATEWAY_URL:-http://127.0.0.1:8787/health}"
STARTED_GATEWAY_PID=""

gateway_up() { curl -s -m 2 "$GATEWAY_URL" | grep -q '"status":"ok"'; }

stop_gateway() {
  if [ -n "$STARTED_GATEWAY_PID" ]; then
    echo "Stopping the gateway this script started (pid $STARTED_GATEWAY_PID)."
    kill "$STARTED_GATEWAY_PID" 2>/dev/null || true
  fi
}

ensure_gateway() {
  if gateway_up; then
    echo "✓ Model gateway already running ($GATEWAY_URL)"
    return
  fi
  if [ ! -f "$SUBAPI_DIR/package.json" ]; then
    echo "✗ Model gateway is not running and no subAPI checkout was found at $SUBAPI_DIR"
    echo "  Get it once:  gh repo clone arjun-techjays/subAPI $SUBAPI_DIR"
    echo "                cd $SUBAPI_DIR && cp .env.example .env && echo SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true >> .env"
    echo "  Or point to it:  SUBAPI_DIR=/path/to/subAPI ./run_local.sh"
    exit 1
  fi
  mkdir -p logs
  echo "Starting the model gateway from $SUBAPI_DIR (log: logs/subapi.log)..."
  (cd "$SUBAPI_DIR" && npm start >"$OLDPWD/logs/subapi.log" 2>&1) &
  STARTED_GATEWAY_PID=$!
  trap stop_gateway EXIT
  for _ in $(seq 1 30); do
    if gateway_up; then
      echo "✓ Model gateway is up"
      return
    fi
    sleep 1
  done
  echo "✗ Gateway did not start within 30 s. Last lines of logs/subapi.log:"
  tail -20 logs/subapi.log
  exit 1
}

ensure_python() {
  command -v uv >/dev/null || { echo "✗ uv is not installed: https://docs.astral.sh/uv/"; exit 1; }
  [ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example"; }
  uv sync -q
}

interactive() {
  echo
  echo "Lakeview Hotel complaint desk. Leave the complaint empty to quit."
  echo "Clock: the mock data is on 7 Dec 2026. Press Enter to keep the current time."
  local now="2026-12-07T10:15"
  while true; do
    echo
    read -r -p "Guest ID or room (e.g. G101 or 304): " guest || break
    [ -z "$guest" ] && break
    read -r -p "Complaint: " text || break
    [ -z "$text" ] && break
    read -r -p "Time [$now]: " t || break
    now="${t:-$now}"
    uv run python run.py --guest "$guest" --text "$text" --now "$now" || true
  done
  echo "Bye."
}

ensure_python
case "${1:-}" in
  test)
    uv run pytest -q
    ;;
  --list|--reset|--resolve)
    uv run python run.py "$@"
    ;;
  evals)
    shift
    ensure_gateway
    uv run python evals/run_evals.py "$@"
    ;;
  "")
    ensure_gateway
    interactive
    ;;
  *)
    ensure_gateway
    uv run python run.py "$@"
    ;;
esac
