#!/usr/bin/env bash
# make demo-M05: start telltale-models (Docker, 127.0.0.1:8090), query it, print demo lines.
# Needs: uv run python -m telltale_models.fetch (and a promoted model in models/artifacts/current
# for adapter mode). Without Docker it runs the service locally. KEEP=1 leaves it running.
set -euo pipefail
cd "$(dirname "$0")/.."
URL="${TELLTALE__MODELS__DECISION__URL:-http://127.0.0.1:8090}"
COMPOSE=(docker compose -p telltale-m05 -f deploy/docker-compose.yml)
LOCAL_PID=""
cleanup() {
  if [[ "${KEEP:-0}" != "1" ]]; then
    if [[ -n "$LOCAL_PID" ]]; then kill "$LOCAL_PID" 2>/dev/null || true; fi
    if [[ "${USED_DOCKER:-0}" == "1" ]]; then "${COMPOSE[@]}" stop telltale-models >/dev/null 2>&1 || true; fi
  fi
}
trap cleanup EXIT

if [[ ! -e models/artifacts/interim/protectai-deberta-v3-injection-v2/meta.json ]]; then
  echo "fetching models (first run) ..."
  uv run python -m telltale_models.fetch >/dev/null
fi

if docker info >/dev/null 2>&1; then
  USED_DOCKER=1
  "${COMPOSE[@]}" up -d --build telltale-models >/dev/null 2>&1
else
  echo "(docker not available: running the service locally)"
  uv run python -m telltale_models serve \
    --set models.decision.adapter_path=models/artifacts/current \
    --set models.decision.interim_path=models/artifacts/interim/protectai-deberta-v3-injection-v2 \
    >/dev/null 2>&1 &
  LOCAL_PID=$!
fi
uv run python scripts/wait_for_http.py "$URL/v1/health" 120 >/dev/null
uv run python -m telltale_models.demo --url "$URL"
