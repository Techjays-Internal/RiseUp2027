#!/usr/bin/env bash
# make demo-M13: the headless evaluator run of the one-click demo (docs/plan/M13-demo-app.md
# "Module demo"). Every target is instrumented (real scanner / Claude Code hooks) and its
# scenario replayed (offline, no API key, deterministic) in a throwaway in-process server;
# prints the scorecard and exits 0 when every target fired its expected sensors.
# Progress goes to stderr; extra flags pass through (e.g. --runtime local, --json).
set -euo pipefail
cd "$(dirname "$0")/.."
echo "\$ make demo-M13   (headless)"
exec uv run telltale demo all --mode replay --headless --quiet "$@"
