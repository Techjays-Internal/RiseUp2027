#!/usr/bin/env bash
# M14 demo: fast eval subset + headline scorecard (full run: uv run python evals/run.py).
set -euo pipefail
cd "$(dirname "$0")/.."
uv run python -m telltale_evals.demo 2>&1 | grep -v "instrumentor is missing" | grep -v "^\S* \S* \[\(info\|warning\|debug\)"
