#!/usr/bin/env bash
# Runs ON a host, sent only by agentops/gate/execute.py after a person approved. One fixed
# subcommand per runbook step: no free-form commands. The check-* steps only read.
#   host_runbook.sh check-restart <service> | restart <service>
#   host_runbook.sh check-log <path>        | remove-log <path>
#   host_runbook.sh check-redeploy <env>    | snapshot-config
#   host_runbook.sh check-gateway           | reload-gateway
set -uo pipefail
STEP="${1:?step}"; ARG="${2:-}"
if [[ -d /opt/bos-model/release/serving ]]; then DIR=/opt/bos-model/release/serving; PREFIX=bos-model
else DIR=/opt/salesops-v15/bos-v1.5; PREFIX=bos-v15; fi
note() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) runbook: $*" >> /var/log/bos-changes.log; }
state() { docker inspect -f '{{.State.Status}} health={{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}} restarts={{.RestartCount}}' "$PREFIX-$1-1" 2>/dev/null; }

case "$STEP" in
  check-restart)
    s=$(state "$ARG") || { echo "no container $PREFIX-$ARG-1 on this host"; exit 1; }
    echo "current: $PREFIX-$ARG-1 $s"
    [[ "$s" == running\ health=healthy* || "$s" == running\ health=none* ]] && { echo "refused: it is already running and healthy"; exit 1; }
    echo "dry run: cd $DIR && docker compose up -d $ARG"; echo "PRECONDITIONS OK" ;;
  restart)
    (cd "$DIR" && docker compose up -d "$ARG" 2>&1 | tail -3); note "restart_service $ARG"
    for _ in $(seq 1 24); do s=$(state "$ARG"); [[ "$s" == running\ health=healthy* || "$s" == running\ health=none* ]] && break; sleep 5; done
    echo "after: $s"; [[ "$s" == running\ health=healthy* || "$s" == running\ health=none* ]] && echo "VERIFIED" ;;
  check-log)
    [[ "$ARG" =~ ^/var/log/[A-Za-z0-9._-]+\.log$ && -f "$ARG" && ! -L "$ARG" ]] || { echo "refused: not a regular /var/log/*.log file"; exit 1; }
    size=$(stat -c %s "$ARG"); (( size >= 1000000000 )) || { echo "refused: $ARG is only $size bytes (needs at least 1 GB)"; exit 1; }
    echo "file: $ARG $((size / 1000000)) MB; disk now $(df --output=pcent / | tail -1 | tr -d ' ')"
    echo "dry run: tail -c 10M $ARG > $ARG.last10mb && rm $ARG"; echo "PRECONDITIONS OK" ;;
  remove-log)
    tail -c 10M "$ARG" > "$ARG.last10mb" && rm -f "$ARG"; note "remove_runaway_log $ARG (last 10 MB kept)"
    pct=$(df --output=pcent / | tail -1 | tr -dc 0-9); echo "disk after: $pct%"; (( pct < 80 )) && echo "VERIFIED" ;;
  check-redeploy)
    last=$(grep ' release: ' /var/log/bos-changes.log 2>/dev/null | tail -1 | cut -c1-20)
    echo "last release: ${last:-unknown}"; echo "changes since:"; awk -v t="$last" '$1 > t && $0 !~ / release: /' /var/log/bos-changes.log 2>/dev/null | tail -5
    newer=$(find "$DIR" -maxdepth 2 \( -name '.env' -o -name '*.yml' -o -name '*.env' \) -newermt "${last:-1970-01-01}" 2>/dev/null)
    echo "config files changed since: ${newer:-none}"
    [[ -n "$newer" || -n "$(awk -v t="$last" '$1 > t && $0 !~ / release: /' /var/log/bos-changes.log 2>/dev/null)" ]] \
      || { echo "refused: nothing changed on the host since the last release"; exit 1; }
    echo "dry run: run the $ARG release again (rebuilds config from Parameter Store)"; echo "PRECONDITIONS OK" ;;
  snapshot-config)
    d=/root/pre-runbook-$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$d"
    find "$DIR" -maxdepth 2 \( -name '.env' -o -name '*.yml' -o -name '*.env' \) -exec cp --parents {} "$d" \; ; echo "config saved to $d" ;;
  check-gateway)
    [[ "$PREFIX" == bos-model ]] || { echo "refused: no gateway on this host"; exit 1; }
    state gateway >/dev/null || { echo "no gateway container"; exit 1; }
    echo "will reload: GATEWAY_KEY_BRAIN, GATEWAY_KEY_BENCH (hashes only), then restart the gateway container"; echo "PRECONDITIONS OK" ;;
  reload-gateway)
    # shellcheck disable=SC1091
    source /opt/salesops-v15/local/server.env; export AWS_DEFAULT_REGION=us-east-1
    get() { aws ssm get-parameter --with-decryption --name "$BOS_SSM_PREFIX/$1" --query Parameter.Value --output text; }
    sha() { printf '%s' "$1" | sha256sum | cut -d' ' -f1; }
    cp "$DIR/.env" "$DIR/.env.previous"; umask 077
    { echo "GATEWAY_KEYS=brain:$(sha "$(get GATEWAY_KEY_BRAIN)"),bench:$(sha "$(get GATEWAY_KEY_BENCH)")"; grep '^GEMINI_API_KEY=' "$DIR/.env.previous" || true; } > "$DIR/.env"
    (cd "$DIR" && docker compose up -d --force-recreate gateway 2>&1 | tail -2); note "reload_gateway_keys"
    for _ in $(seq 1 12); do curl -fs http://127.0.0.1:8088/health/ready >/dev/null && { echo "gateway ready"; echo "VERIFIED"; exit 0; }; sleep 5; done
    echo "gateway not ready" ;;
  *) echo "unknown step $STEP"; exit 2 ;;
esac
