#!/usr/bin/env bash
# H03 demo: the golden run of Telltale's own agent (failures by category before → after, cost
# and latency per run; cached, no spend) and one live check per harness guard.
set -euo pipefail
cd "$(dirname "$0")/.."
export TELLTALE__SDK__EXPORTER=none
uv run python -m telltale_evals.h03_demo
