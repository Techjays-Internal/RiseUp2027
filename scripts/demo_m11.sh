#!/usr/bin/env bash
# M11 module demo: Claude Code capture on a temp sandbox (recorded payloads by default;
# TELLTALE_DEMO_LIVE=1 runs a real budget-capped `claude -p`). Writes nothing outside a temp dir.
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run --quiet python -m telltale_claude_code.demo "$@"
