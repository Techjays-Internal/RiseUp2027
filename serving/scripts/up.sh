#!/usr/bin/env bash
# Single entry point to bring the Week 2 serving stack up.
# Usage: ./serving/scripts/up.sh
set -euo pipefail
cd "$(dirname "$0")/.."   # -> serving/
ROOT="$(cd .. && pwd)"

if [ ! -f "$ROOT/.env" ]; then
  echo "No .env found at repo root — copying .env.example. Edit it (at least GEMINI_API_KEY) before relying on it." >&2
  cp "$ROOT/.env.example" "$ROOT/.env"
fi

if ! docker info >/dev/null 2>&1; then
  echo "Docker isn't reachable. If you're using Colima: colima start" >&2
  exit 1
fi

set -a; source "$ROOT/.env"; set +a
printf '%s' "$LITELLM_MASTER_KEY" > ./prometheus/litellm_token
chmod 600 ./prometheus/litellm_token

echo "==> Building finetuned-server image"
docker-compose build finetuned-server

echo "==> Starting stack (ollama, finetuned-server, gateway, prometheus, grafana)"
docker-compose up -d

echo "==> Waiting for ollama to be healthy"
until [ "$(docker inspect -f '{{.State.Health.Status}}' bos-ollama 2>/dev/null)" = "healthy" ]; do
  sleep 2
done

echo "==> Pulling base model (qwen2.5:0.5b) into the ollama volume if not already present"
docker exec bos-ollama ollama pull qwen2.5:0.5b

echo "==> Waiting for gateway to be healthy"
until [ "$(docker inspect -f '{{.State.Health.Status}}' bos-gateway 2>/dev/null)" = "healthy" ]; do
  sleep 2
done

echo ""
echo "Stack is up:"
echo "  Gateway (OpenAI-compatible):  http://localhost:4000  (Authorization: Bearer \$LITELLM_MASTER_KEY)"
echo "  Ollama (direct, debug only):  http://localhost:11434"
echo "  Fine-tuned server (direct):   http://localhost:8001"
echo "  Prometheus:                   http://localhost:9090"
echo "  Grafana:                      http://localhost:3000  (admin / see .env)"
echo ""
echo "Run ./serving/scripts/healthcheck.sh to smoke-test all of the above."
