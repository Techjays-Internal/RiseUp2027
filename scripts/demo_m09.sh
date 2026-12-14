#!/usr/bin/env bash
# make demo-M09: start the Telltale server, replay the fixtures into ingest, print live SSE
# findings, the overview numbers and a session report (docs/plan/M09-server-api.md
# "Module demo"). Uses a throwaway DuckDB file and report folder under $TMPDIR.
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONWARNINGS=ignore uv run python -m telltale_server.app.demo_m09 "$@"
