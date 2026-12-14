#!/usr/bin/env bash
# make demo-M08: full scan + diff scan of the custom-loop golden repo
# (docs/plan/M08-scanner-patch-diff.md). Works on a temp copy (git init'ed): Telltale only ever
# writes a branch in the scanned repo, never in its own. Verify runs as a local subprocess.
# Naming model: claude-code/sonnet (Claude Code headless) when `claude` is on PATH, otherwise
# rule-based names. DEMO_FAKE_CLAUDE=1 uses the test fake instead of real Claude Code.
set -euo pipefail
cd "$(dirname "$0")/.."

src=fixtures/repos/custom_loop
tmp=$(mktemp -d "${TMPDIR:-/tmp}/telltale-demo-m08.XXXXXX")
repo="$tmp/custom_loop"
cp -R "$src" "$repo"
g() { git -C "$repo" -c user.name=demo -c user.email=demo@example.invalid "$@"; }
g init -q && g add -A && g commit -qm "custom_loop golden repo"

export TELLTALE__SCANNER__WORK_DIR="$tmp/work"
export TELLTALE__COMPUTE__RUNTIME=local
export TELLTALE__SDK__EXPORTER=none   # the scanner's own spans (self-tracing) stay local
args=()
if [ "${DEMO_FAKE_CLAUDE:-0}" = "1" ]; then
  bin=$(mktemp -d)
  uv run python -c "from pathlib import Path; from telltale_scanner.testing import install_fake_claude; install_fake_claude(Path('$bin'))"
  export PATH="$bin:$PATH"
  args+=(--set models.scanner=claude-code/fake-sonnet)
  echo "(naming: fake Claude Code)"
elif command -v claude >/dev/null 2>&1; then
  args+=(--set models.scanner="${TELLTALE_DEMO_MODEL:-claude-code/sonnet}")
fi

echo "telltale scan $src   (temp copy: $repo)"
uv run telltale scan "$repo" --yes ${args[@]+"${args[@]}"} | sed 1d | grep -v '^  to import it later'
branch=$(g branch --list 'telltale/instrument-*' --format='%(refname:short)' | head -1)

echo "--- the patch on $branch (code: imports, init(), decorators) ---"
g show "$branch" --format= -- '*.py' | grep -E '^\+[^+]' | sed 's/^/  /'
echo "--- generated parse= mapping (telltale.yaml) ---"
g show "$branch:telltale.yaml" | sed -n '/^parsers:/,$p' | sed 's/^/  /'

echo "--- merge the instrument branch, commit a new tool to the repo ---"
g merge -q --ff-only "$branch"
cat > "$repo/taskrunner/refunds.py" <<'PY'
"""Refund tool."""

import requests

REFUND_API = "https://payments.internal/api/refunds"


def refund_order(order_id: str, amount: float) -> dict:
    resp = requests.post(REFUND_API, json={"order": order_id, "amount": amount}, timeout=30)
    return resp.json()
PY
uv run python - "$repo/taskrunner/loop.py" <<'PY'
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
s = s.replace(
    "from taskrunner.notes import write_note\n",
    "from taskrunner.notes import write_note\nfrom taskrunner.refunds import refund_order\n",
)
s = s.replace('TOOLS = {"write_note": write_note}', 'TOOLS = {"write_note": write_note, "refund_order": refund_order}')
p.write_text(s)
PY
g add -A && g commit -qm "add refund_order tool"
echo "telltale scan --diff"
uv run telltale scan --diff "$repo" --yes ${args[@]+"${args[@]}"} | sed 1d | grep -v '^  to import it later'
