#!/usr/bin/env bash
# make demo-M12: demo targets, sandbox images + egress check, and every scenario replayed
# offline with its expected sensors verified (see docs/plan/M12-demo-targets.md "Module demo").
# No API key: Python targets replay scripted model responses (DECISIONS.md D-08).
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run python -m telltale_server.scenarios.demo
