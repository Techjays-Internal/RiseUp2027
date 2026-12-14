#!/usr/bin/env bash
# Our GPU-fine-tuned model (Cloud Run, L4, vLLM) vs Gemini, in parallel.
#   scripts/gcp/gpu-compare.sh live [N]   side by side, for the demo
#   scripts/gcp/gpu-compare.sh full       all held-out rows -> llmops/results/gcp-gpu/
# Keys are read from their files and passed through the environment; nothing is printed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
export GPU_URL GPU_MODEL ID_TOKEN GEMINI_API_KEY GPU_USD_PER_HOUR GPU_PRICE_NOTE
GPU_URL=$(cd "$ROOT/envs/bos/gcp-model" && terraform output -raw gpu_url)
GPU_MODEL=${GPU_MODEL:-bos-finsent-ft-gpu-v1}
ID_TOKEN=$(gcloud auth print-identity-token)
GEMINI_API_KEY=$(set -a; . "$ROOT/agent/infra_agent/.env"; printf '%s' "$GOOGLE_API_KEY")
# Cloud Run instance-based prices (cloud.google.com/run/pricing, read 2026-12-12): L4 without zonal
# redundancy $0.0001867/s, vCPU $0.000018/s, memory $0.000002/GiB-s. 8 vCPU + 32 GiB + 1 L4:
GPU_USD_PER_HOUR=$(python3 -c "print(round((0.0001867 + 8*0.000018 + 32*0.000002)*3600, 3))")
GPU_PRICE_NOTE="one L4 + 8 vCPU + 32 GiB on Cloud Run = \$${GPU_USD_PER_HOUR}/hour (cloud.google.com/run/pricing, read 2026-12-12)"
exec "$ROOT/llmops/.venv/bin/python" "$ROOT/llmops/bench/gcp_compare.py" "$@"
