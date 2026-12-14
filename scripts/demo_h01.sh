#!/usr/bin/env bash
# H01 demo: before/after scorecard, the cascade, and the candidate's D-17 gate verdict.
set -euo pipefail
cd "$(dirname "$0")/.."
uv run python -m telltale_evals.h01_demo
