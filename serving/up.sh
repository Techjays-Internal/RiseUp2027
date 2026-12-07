#!/usr/bin/env bash
# Runs ON the GPU host (via `make serve`). Reads secrets from SSM into a root-only .env, starts the
# stack, waits for health, and records the exact image digests that ran (evidence of what was served).
set -euo pipefail
cd "$(dirname "$0")"
source /opt/w2/host.env
source /opt/w2/state/secrets.env

get() { aws ssm get-parameter --name "$SSM_PREFIX/$1" --with-decryption --query Parameter.Value --output text 2>/dev/null || true; }
umask 077
{
  cat /opt/w2/state/secrets.env
  echo "GEMINI_API_KEY=$(get GEMINI_API_KEY)"
  echo "HF_TOKEN=$(get HF_TOKEN)"
  [ -f ../serving.env ] && cat ../serving.env   # optional overrides (image tags, model), committed
} > .env

docker compose up -d --remove-orphans
echo "waiting for vLLM to load the model (first start downloads ~15 GB)..."
for i in $(seq 1 120); do
  s=$(docker inspect -f '{{.State.Health.Status}}' bos-llm-vllm-1 2>/dev/null || echo starting)
  [ "$s" = healthy ] && break
  [ "$s" = unhealthy ] && { docker compose logs --tail 80 vllm; exit 1; }
  sleep 15
done
docker compose ps
mkdir -p ../results/serving
docker compose images --format json > ../results/serving/images-$(date -u +%Y%m%dT%H%M%SZ).json || docker compose images
curl -fsS http://127.0.0.1:4000/health/liveliness && echo
curl -fsS -H "Authorization: Bearer $LITELLM_MASTER_KEY" http://127.0.0.1:4000/v1/models
echo
