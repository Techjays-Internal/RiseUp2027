#!/usr/bin/env bash
# Smoke-test every service, then send one real chat-completion request through
# the gateway to each backend model, so you see end-to-end wiring, not just
# container health flags.
set -euo pipefail
cd "$(dirname "$0")/.."   # -> serving/
ROOT="$(cd .. && pwd)"
set -a; source "$ROOT/.env"; set +a

fail=0

check() {
  local name="$1" url="$2"
  if curl -sf --max-time 5 "$url" >/dev/null; then
    echo "OK   $name ($url)"
  else
    echo "FAIL $name ($url)"
    fail=1
  fi
}

echo "== Container health =="
check "ollama"           "http://localhost:11434/api/tags"
check "finetuned-server" "http://localhost:8001/health"
check "gateway"          "http://localhost:4000/health/liveliness"
check "prometheus"       "http://localhost:9090/-/healthy"
check "grafana"          "http://localhost:3000/api/health"

echo ""
echo "== Gateway -> base model =="
curl -sf --max-time 30 http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"bos-base-qwen","messages":[{"role":"user","content":"Say OK."}],"max_tokens":10}' \
  | python3 -m json.tool || fail=1

echo ""
echo "== Gateway -> fine-tuned model =="
curl -sf --max-time 30 http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"bos-finetuned-finance-v1","messages":[{"role":"user","content":"The company reported record profits this quarter."}],"max_tokens":10}' \
  | python3 -m json.tool || fail=1

echo ""
echo "== Gateway metrics (Prometheus should be scraping this) =="
curl -sf --max-time 5 -H "Authorization: Bearer $LITELLM_MASTER_KEY" http://localhost:4000/metrics | head -5 || fail=1

exit $fail
