#!/usr/bin/env bash
# Offline end-to-end demo (no LLM, no Docker, no network): one BOS incident through triage and the approval gate.
# Uses a throw-away state dir, so it never touches your real ledger.
set -u
cd "$(dirname "$0")/.."
PY=${PY:-python3}
S=$(mktemp -d)
INC=${1:-$($PY - <<'PYEOF'
import json, glob
for f in sorted(glob.glob("answers/*.json")):
    a = json.load(open(f))
    if a["label"] == "migration-lock-d2":   # hard case: cause only visible via postgres + metric, decoy 429s
        print(a["id"])
PYEOF
)}
say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

say "1. The alert (what the on-call sees)"; cat incidents/$INC/alert.json
say "2. Agent triage (read-only tools, trace saved) and proposal to the gate"
$PY -m bosops triage $INC --propose --state $S --show-truth --out $S/report.md | sed -n '1,60p'
PID=$(ls $S/proposals | head -1 | sed 's/.json//')
say "3. Things the agent / a careless operator must NOT be able to do"
echo "-- execute with no approval:";            $PY -m bosops execute $PID --state $S
echo "-- the agent approving its own proposal:"; $PY -m bosops approve $PID --as agent --state $S
echo "-- 'claude' approving:";                   $PY -m bosops approve $PID --as claude --state $S
echo "-- a stranger approving:";                 $PY -m bosops approve $PID --as mallory --state $S
say "4. A human approves, then it executes exactly what was approved"
$PY -m bosops approve $PID --as ajith --state $S
$PY -m bosops execute $PID --state $S
echo "-- replaying the same approval:";          $PY -m bosops execute $PID --state $S
say "5. Audit log (hash-chained)"
$PY -m bosops audit --state $S | cut -c1-200
say "Trace of the triage run: $S/report.trace.jsonl ($(wc -l < $S/report.trace.jsonl) steps)"

mkdir -p evidence/audit && [ -n "${SAVE_AUDIT:-}" ] && cp $S/audit.jsonl evidence/audit/demo_offline_audit.jsonl && echo "audit log saved to evidence/audit/demo_offline_audit.jsonl"
