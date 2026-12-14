#!/usr/bin/env bash
# make demo-M03: ingest every fixture into a fresh DuckDB file and print a summary
# (see docs/plan/M03-ingest-storage.md "Module demo").
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONWARNINGS=ignore uv run python -m telltale_server.ingest.demo "$@"
