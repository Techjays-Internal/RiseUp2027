#!/usr/bin/env bash
# make demo-M10: build the dashboard into server/static, start the real Telltale server on :8080
# (or a free port) with the fixtures loaded, run the real-server Playwright e2e and save a
# screenshot of every page to docs/progress/screens/M10-*.png (docs/plan/M10-dashboard.md
# "Module demo"). Pass --keep to leave the server running for a look around.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -d dashboard/node_modules ]; then
  npm ci --prefix dashboard --no-audit --no-fund >/dev/null
fi
cd dashboard
node scripts/demo-m10.mjs "$@"
