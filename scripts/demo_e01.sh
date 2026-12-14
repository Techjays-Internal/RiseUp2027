#!/usr/bin/env bash
# E01 module demo: the scanner agent's week-3 evals, from committed run records (no LLM call).
set -euo pipefail
cd "$(dirname "$0")/.."
export TELLTALE__SDK__EXPORTER=none
uv run python -m telltale_evals.agent.demo 2>/dev/null
