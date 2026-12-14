#!/usr/bin/env bash
# LIVE demo: a REAL `docker restart` of a Week 2 container, but only through the approval gate.
# Needs: Colima running, container bos-finetuned-server up (Week 2 stack). Touches nothing else.
set -u
cd "$(dirname "$0")/.."
PY=${PY:-python3}; S=$(mktemp -d)
say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
C=${LIVE_CONTAINER:-bos-prometheus}   # a container the Week 2 stack can restart; map: bos-gateway=model-gateway, bos-ollama=ollama
SVC=${LIVE_SERVICE:-model-gateway}
docker inspect bos-gateway >/dev/null 2>&1 || { echo "bos-gateway not found. Start the Week 2 stack from week2/serving (docker-compose up -d gateway) first."; exit 1; }
docker start bos-gateway >/dev/null 2>&1; sleep 3
INC=$($PY - <<'PYEOF'
import json, glob
for f in sorted(glob.glob("answers/*.json")):
    a = json.load(open(f))
    if a["label"] == "captured-oom":
        print(a["id"])
PYEOF
)
say "1. Before: container start time"; docker inspect -f '{{.State.StartedAt}} status={{.State.Status}}' bos-gateway
say "2. An operator proposes restarting the model gateway for real incident $INC (live dry run inspects the real container)"
$PY -m bosops propose $INC restart_service '{"service":"model-gateway"}' --live --state $S
PID=$(ls $S/proposals | head -1 | sed 's/.json//')
say "3. Without approval nothing happens"; $PY -m bosops execute $PID --live --state $S
say "4. Human approves, then the REAL restart runs and is verified (container must be running)"
$PY -m bosops approve $PID --as ajith --state $S && $PY -m bosops execute $PID --live --state $S
say "5. After"; docker inspect -f '{{.State.StartedAt}} status={{.State.Status}}' bos-gateway
say "6. Audit"; $PY -m bosops audit --state $S | cut -c1-190

mkdir -p evidence/audit && [ -n "${SAVE_AUDIT:-}" ] && cp $S/audit.jsonl evidence/audit/demo_live_audit.jsonl && echo "audit log saved to evidence/audit/demo_live_audit.jsonl"
