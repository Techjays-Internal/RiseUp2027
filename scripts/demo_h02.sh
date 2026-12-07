#!/usr/bin/env bash
# H02 demo: held-out before/after, dev summary, the model-only bar and the candidate gate.
set -euo pipefail
cd "$(dirname "$0")/.."
uv run python -m telltale_evals.h02_demo
