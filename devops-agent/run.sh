#!/usr/bin/env bash
# Context-Aware DevOps Agent — LangGraph-backed, runs on the CLI.
# Scans this project deterministically, then interactively walks you through
# every gap it finds (fix / explain / skip), one at a time.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(dirname "$here")"

source "$root/backend/.venv/bin/activate"
set -a
source "$root/backend/.env" 2>/dev/null || true
set +a

exec python3 "$here/cli.py"
