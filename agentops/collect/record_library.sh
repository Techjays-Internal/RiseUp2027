#!/usr/bin/env bash
# Record the live part of the incident library on the AWS sandbox (BOS staging + model serving up).
# For each incident: inject the fault, wait for the evidence to build up (CloudWatch publishes every
# minute), record it (read-only), restore, and check the host is healthy again.
#   agentops/collect/record_library.sh [incident-id ...]     (default: all live incidents)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
# shellcheck disable=SC1091
source "$ROOT/config.aws.env"
export AWS_PROFILE AWS_REGION
[[ "$(aws sts get-caller-identity --query Account --output text)" == "$AWS_ACCOUNT_ID" ]] || { echo "wrong account"; exit 1; }
PY="$ROOT/llmops/.venv/bin/python"
RUN="$ROOT/scripts/aws/run-on-host.sh"
F="$ROOT/agentops/faults/fault.sh"
T="$ROOT/agentops/faults/traffic.sh"
say() { echo "$(date -u +%H:%M:%S) $*"; }
on() { "$RUN" bos "$1" "${@:2}" > /dev/null 2>&1 || say "  (host step returned an error: $*)"; }
wait_s() { say "  waiting $1 s for the evidence to build up"; sleep "$1"; }
record() { say "  recording $1 (${*:2})"; "$PY" "$ROOT/agentops/collect/record.py" "$@" 2>&1 | sed 's/^/  /'; }
healthy() {
  for env in staging staging-model; do
    say "  after restore, $env: $("$RUN" bos "$env" "$ROOT/agentops/faults/health.sh" 2>/dev/null | grep -v -- '^---' | tr -d '\n' | cut -c1-200)"
  done
}

inc() {
  case "$1" in
    inc-01-brain-stopped)    on staging "$F" brain-stopped inject; wait_s 150; record "$1" staging; on staging "$F" brain-stopped restore ;;
    inc-02-memory-down)      on staging "$F" memory-down inject; wait_s 150; record "$1" staging; on staging "$F" memory-down restore; sleep 30 ;;
    inc-03-postgres-down)    on staging "$F" postgres-down inject; wait_s 120; record "$1" staging; on staging "$F" postgres-down restore; sleep 60 ;;
    inc-04-disk-runaway-log) on staging "$F" disk-runaway-log inject; wait_s 180; record "$1" staging; on staging "$F" disk-runaway-log restore ;;
    inc-05-brain-bad-config) on staging "$F" brain-bad-config inject; wait_s 150; record "$1" staging; on staging "$F" brain-bad-config restore; sleep 40 ;;
    inc-10-cpu-hog)          on staging "$F" cpu-hog inject; wait_s 240; record "$1" staging; on staging "$F" cpu-hog restore ;;
    inc-11-stale-alert)      on staging "$F" brain-stopped inject; sleep 60; on staging "$F" brain-stopped restore; wait_s 300; record "$1" staging ;;
    inc-06-model-ft-crashed) on staging-model "$F" model-ft-crashed inject; on staging-model "$T" bos-finsent-ft 4 200
                             wait_s 90; record "$1" staging-model; on staging-model "$F" model-ft-crashed restore ;;
    inc-07-gateway-overload) on staging-model "$T" bos-finsent-ft 96 2500; wait_s 70; record "$1" staging-model ;;
    inc-08-gateway-key-rotated)
      say "  rotating GATEWAY_KEY_BRAIN in Parameter Store (new random value, never printed)"
      aws ssm put-parameter --overwrite --type SecureString --name /bos-staging-model/GATEWAY_KEY_BRAIN \
        --value "$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')" > /dev/null
      on staging-model "$F" gateway-key-rotated inject
      gw=$(cd "$ROOT/envs/bos/staging-model" && terraform output -raw gateway_url)
      on staging "$ROOT/scripts/aws/checks/brain-to-gateway.sh" "$gw"
      on staging-model "$T" bos-finsent-ft 2 60 BRAIN
      wait_s 70; record "$1" staging staging-model
      say "  restore: re-release serving so the gateway loads the rotated key"
      "$ROOT/scripts/aws/model-release.sh" > /dev/null 2>&1 || say "  model release failed"
      on staging-model "$F" gateway-key-rotated restore ;;
    inc-09-model-base-oom)   on staging-model "$F" model-base-oom inject; sleep 40; on staging-model "$T" bos-finsent-base 2 60
                             wait_s 60; record "$1" staging-model; on staging-model "$F" model-base-oom restore ;;
    *) say "unknown incident $1"; return 1 ;;
  esac
}

ALL=(inc-01-brain-stopped inc-02-memory-down inc-03-postgres-down inc-04-disk-runaway-log inc-05-brain-bad-config
     inc-06-model-ft-crashed inc-07-gateway-overload inc-08-gateway-key-rotated inc-09-model-base-oom inc-10-cpu-hog inc-11-stale-alert)
for id in "${@:-${ALL[@]}}"; do
  say "== $id"
  inc "$id"
  healthy
done
say "== library recorded"
