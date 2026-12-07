#!/usr/bin/env bash
# Runs ON the host. Issues gateway virtual keys with their own rate limits, so no caller ever holds
# the master key or a vendor key. Keys are written to /opt/w2/state (root only), never printed.
#   bench   the measurement scripts: high limits, so the gateway is not the bottleneck under load
#   brain   what BOS's Brain would use: the fine-tuned model only, 60 requests/min, 200k tokens/min, $10 budget
set -euo pipefail
source /opt/w2/state/secrets.env
mk() {
  local alias=$1 models=$2 rpm=$3 tpm=$4 budget=$5 out=/opt/w2/state/key-$1
  [ -s "$out" ] && { echo "key $alias exists"; return; }
  curl -fsS http://127.0.0.1:4000/key/generate \
    -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H 'Content-Type: application/json' \
    -d "{\"key_alias\":\"$alias\",\"models\":$models,\"rpm_limit\":$rpm,\"tpm_limit\":$tpm,\"max_budget\":$budget}" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["key"])' > "$out"
  chmod 600 "$out"
  echo "key $alias created (models $models, rpm $rpm, tpm $tpm, budget \$$budget)"
}
mk bench '["base","ft","gemini"]' 6000 5000000 20
mk brain '["ft"]' 60 200000 10
