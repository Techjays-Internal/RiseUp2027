#!/usr/bin/env bash
# Run the gateway half of the stack on a laptop, without a GPU: LiteLLM + Postgres + Prometheus +
# Grafana, with the hosted model ("gemini") as the only working backend. Used on 11 Dec while the
# sandbox's GPU quota was in AWS review (EXCEPTIONS.md E4), so the gateway, its limits, the Brain's
# Gemini-format route, the dashboard and the hosted-model measurements are real, not waiting on a GPU.
#   serving/local.sh up | keys | down
set -euo pipefail
cd "$(dirname "$0")"
STATE=.local-state; mkdir -p "$STATE"
ENVF=.env.local
case "${1:-up}" in
up)
  [ -f ../.env ] || { echo "copy .env.example to .env and set GEMINI_API_KEY"; exit 1; }
  gk=$(grep -E '^GEMINI_API_KEY=' ../.env | cut -d= -f2- | tr -d '\r')
  [ -n "$gk" ] || { echo "GEMINI_API_KEY is empty in .env"; exit 1; }
  if [ ! -f "$ENVF" ]; then
    umask 077
    { echo "LITELLM_MASTER_KEY=sk-$(openssl rand -hex 24)"; echo "LITELLM_DB_PASSWORD=$(openssl rand -hex 16)"
      echo "GRAFANA_ADMIN_PASSWORD=$(openssl rand -hex 12)"; } > "$ENVF"
  fi
  grep -v '^GEMINI_API_KEY=' "$ENVF" > "$ENVF.tmp"; echo "GEMINI_API_KEY=$gk" >> "$ENVF.tmp"; mv "$ENVF.tmp" "$ENVF"
  docker compose --env-file "$ENVF" up -d postgres litellm prometheus grafana
  for i in $(seq 1 60); do curl -fsS http://127.0.0.1:4000/health/liveliness >/dev/null 2>&1 && break; sleep 5; done
  curl -fsS http://127.0.0.1:4000/health/liveliness; echo
  mkdir -p ../results/serving
  docker compose --env-file "$ENVF" images --format json > ../results/serving/images-local-$(date -u +%Y%m%dT%H%M%SZ).json || true
  ;;
keys)
  mk=$(grep '^LITELLM_MASTER_KEY=' "$ENVF" | cut -d= -f2-)
  gen() { [ -s "$STATE/key-$1" ] && return; curl -fsS http://127.0.0.1:4000/key/generate -H "Authorization: Bearer $mk" \
      -H 'Content-Type: application/json' -d "$2" | python -c 'import json,sys; print(json.load(sys.stdin)["key"])' > "$STATE/key-$1"; echo "key $1 created"; }
  gen bench '{"key_alias":"bench-local","models":["gemini"],"rpm_limit":600,"tpm_limit":5000000,"max_budget":5}'
  gen brain '{"key_alias":"brain-local","models":["gemini"],"rpm_limit":10,"tpm_limit":200000,"max_budget":1}'
  ;;
down) docker compose --env-file "$ENVF" down ;;
esac
