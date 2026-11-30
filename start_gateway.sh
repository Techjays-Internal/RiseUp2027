#!/usr/bin/env bash
# Terminal 1: start the subAPI model gateway and keep it running (Ctrl+C to stop).
#
#   ./start_gateway.sh
#   SUBAPI_DIR=/path/to/subAPI ./start_gateway.sh
set -euo pipefail

cd "$(dirname "$0")"
SUBAPI_DIR="${SUBAPI_DIR:-../subAPI}"
PORT=8787

# Already running?
if curl -s -m 2 "http://127.0.0.1:$PORT/health" | grep -q '"status":"ok"'; then
  echo "✓ A gateway is already running on port $PORT. Nothing to do."
  echo "  To restart it:  kill \$(lsof -t -iTCP:$PORT -sTCP:LISTEN) && ./start_gateway.sh"
  exit 0
fi

# Get subAPI the first time.
if [ ! -f "$SUBAPI_DIR/package.json" ]; then
  echo "subAPI not found at $SUBAPI_DIR, cloning it..."
  gh repo clone arjun-techjays/subAPI "$SUBAPI_DIR"
fi

cd "$SUBAPI_DIR"

# First-time config: copy .env and allow the extra parameters LangChain sends.
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created $SUBAPI_DIR/.env"
fi
if ! grep -q '^SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true' .env; then
  sed -i '' '/^SUBAPI_IGNORE_UNSUPPORTED_PARAMS=/d' .env
  echo "SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true" >> .env
fi

echo "Starting subAPI on http://127.0.0.1:$PORT (Ctrl+C to stop)..."
exec npm start
