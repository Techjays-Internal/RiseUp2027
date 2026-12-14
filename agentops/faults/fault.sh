#!/usr/bin/env bash
# Runs ON a host through SSM, to record the incident library (agentops/collect/record.py). Sandbox only.
#   fault.sh <fault> inject|restore
# Each inject writes what an operator (or a broken process) would have done; restore puts it back.
# Hand changes are written to the host's change log like any operator change.
set -uo pipefail
FAULT="${1:?fault}"; MODE="${2:?inject|restore}"
BOS=/opt/salesops-v15/bos-v1.5
MODEL=/opt/bos-model/release/serving
note() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >> /var/log/bos-changes.log; }
bos() { (cd "$BOS" && docker compose "$@"); }
model() { (cd "$MODEL" && docker compose "$@"); }

case "$FAULT:$MODE" in
  # ---------------------------------------------------------------- BOS staging host
  brain-stopped:inject)      docker stop bos-v15-brain-1 >/dev/null ;;                      # no note: a crash, not a change
  brain-stopped:restore)     bos up -d brain >/dev/null 2>&1 ;;
  memory-down:inject)        docker kill bos-v15-memory-1 >/dev/null ;;
  memory-down:restore)       bos up -d memory >/dev/null 2>&1 ;;
  postgres-down:inject)      docker stop bos-v15-postgres-1 >/dev/null ;;
  postgres-down:restore)     bos up -d postgres >/dev/null 2>&1 && sleep 10 && bos up -d >/dev/null 2>&1 ;;
  disk-runaway-log:inject)   # a debug log left on: one file grows until the disk passes 85%
    used=$(df --output=used -B1 / | tail -1); total=$(df --output=size -B1 / | tail -1)
    need=$(( total * 88 / 100 - used )); (( need > 0 )) && fallocate -l "$need" /var/log/salesops-debug.log
    note "config: LOG_LEVEL=debug enabled for salesops (temporary, for a support ticket)" ;;
  disk-runaway-log:restore)  rm -f /var/log/salesops-debug.log; note "config: LOG_LEVEL back to info; debug log removed" ;;
  brain-bad-config:inject)   # a config change the Brain refuses at startup (tested: pydantic literal_error): it restarts in a loop
    cp "$BOS/.env" /root/env.before-incident
    sed -i 's/^BRAIN_MEMORY_BACKEND=.*/BRAIN_MEMORY_BACKEND=postgres-v2/' "$BOS/.env"
    note "config: .env BRAIN_MEMORY_BACKEND=postgres-v2 (Memory store migration, step 1)"
    bos up -d brain >/dev/null 2>&1 ;;
  brain-bad-config:restore)  cp /root/env.before-incident "$BOS/.env"; note "rollback: .env restored"
    bos up -d brain >/dev/null 2>&1 ;;
  cpu-hog:inject)            # an unrelated runaway process on the host (a stuck backup compression job)
    for i in 1 2 3 4; do nohup bash -c 'exec -a "gzip-backup-job" sha256sum /dev/zero' >/dev/null 2>&1 & done ;;
  cpu-hog:restore)           pkill -f gzip-backup-job || true ;;
  stale-alert:inject)        true ;;  # nothing broken: the alert was raised by an earlier, already-recovered blip
  stale-alert:restore)       true ;;
  # ---------------------------------------------------------------- model serving host
  model-ft-crashed:inject)   docker kill bos-model-llm-ft-1 >/dev/null ;;
  model-ft-crashed:restore)  model up -d llm-ft >/dev/null 2>&1 ;;
  model-base-oom:inject)     # a memory limit set too low in a hand edit: the server is OOM-killed as it loads (tested)
    printf 'services:\n  llm-base:\n    mem_limit: 700m\n    memswap_limit: 700m\n' > "$MODEL/compose.override.yml"
    note "config: compose.override.yml mem_limit 700m on llm-base (capacity tuning)"
    model up -d llm-base >/dev/null 2>&1 ;;
  model-base-oom:restore)    rm -f "$MODEL/compose.override.yml"; note "rollback: compose.override.yml removed"
    model up -d --force-recreate llm-base >/dev/null 2>&1 ;;
  gateway-key-rotated:inject) # the laptop rotated GATEWAY_KEY_BRAIN in Parameter Store (record.py); the gateway kept the old hash
    note "secrets: GATEWAY_KEY_BRAIN rotated in Parameter Store (quarterly rotation)" ;;
  gateway-key-rotated:restore) note "secrets: gateway restarted to load the rotated key" ;;
  traffic:inject)            # client traffic for the gateway incidents: traffic <model> <concurrency> <requests>
    true ;;
  *) echo "unknown fault or mode: $FAULT $MODE"; exit 2 ;;
esac
echo "$FAULT $MODE done"
