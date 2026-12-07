#!/usr/bin/env bash
# M11-T05 end-to-end check with a real headless Claude Code session (needs Claude Code and
# a logged-in account; budget-capped, haiku, <= 6 turns per run).
#
# Runs the `sandbox` tests: a temp git repo with Telltale installed at project scope, a
# short `claude -p` task that runs a shell command (Bash) and edits a file (Edit), against
# M03's real ingest router over a temp DuckDB; then the same task with the server stopped.
# Nothing is installed into ~/.claude or this repo's .claude/.
set -euo pipefail
cd "$(dirname "$0")/../.."
if ! command -v "${TELLTALE__CLAUDE_CODE__CLI:-claude}" >/dev/null 2>&1; then
  echo "Claude Code CLI not found: install it (curl -fsSL https://claude.ai/install.sh | bash)" >&2
  exit 127
fi
exec uv run pytest bridges/claude_code/tests/integration/test_m11_t05_headless.py \
  -m sandbox -v -rs "$@"
