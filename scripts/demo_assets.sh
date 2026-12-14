#!/usr/bin/env bash
# D01-T04: regenerate the presentation assets in docs/demo/assets/ (1920×1080 screenshots of the
# launch page, Instrument, Sensor monitor, a finding detail, the BMAD refusal and the dark
# dashboard, plus a backup Playwright recording of the flow in replay mode). Starts its own
# Telltale server (throwaway data dir, local runtime: no Docker, no API keys).
#   scripts/demo_assets.sh [--no-video]
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -d dashboard/node_modules ]; then
  npm ci --prefix dashboard --no-audit --no-fund >/dev/null
fi
# all 4 tiles should show a normal status: fetch the pinned third-party sources (gitignored;
# a no-op when already pinned). Without network the run goes on and those tiles say so.
uv run python scripts/fetch_targets.py || echo "demo_assets: could not fetch every target source; continuing"
cd dashboard
node scripts/demo-assets.mjs "$@"
