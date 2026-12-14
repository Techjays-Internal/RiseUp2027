#!/usr/bin/env bash
# make demo-M07: dry-run scan of the LangGraph golden repo (docs/plan/M07-scanner-discovery.md).
# Naming model: claude-code/sonnet (Claude Code headless) when `claude` is on PATH, otherwise
# rule-based names. DEMO_FAKE_CLAUDE=1 uses the test fake instead of real Claude Code.
# Scans the committed tree (HEAD) of fixtures/repos/langgraph_support.
set -uo pipefail
cd "$(dirname "$0")/.."

repo=fixtures/repos/langgraph_support
args=(scan --dry-run "$repo")
if [ "${DEMO_FAKE_CLAUDE:-0}" = "1" ]; then
  bin=$(mktemp -d)
  uv run python -c "from pathlib import Path; from telltale_scanner.testing import install_fake_claude; install_fake_claude(Path('$bin'))"
  export PATH="$bin:$PATH"
  args+=(--set models.scanner=claude-code/fake-sonnet)
  echo "(naming: fake Claude Code)"
elif command -v claude >/dev/null 2>&1; then
  args+=(--set models.scanner="${TELLTALE_DEMO_MODEL:-claude-code/sonnet}")
fi

echo "telltale scan --dry-run $repo"
uv run telltale "${args[@]}"
