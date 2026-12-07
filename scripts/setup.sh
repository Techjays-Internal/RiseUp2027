#!/usr/bin/env bash
# One-time setup on macOS / Linux / WSL:  bash scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --all-groups
[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example"; }
uv run python -m support_agent seed
uv run python -m support_agent health
