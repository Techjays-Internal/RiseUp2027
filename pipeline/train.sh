#!/usr/bin/env bash
# Runs ON the GPU host (via `make train`). The GPU has 24 GB, so serving pauses while training runs:
#   stop vLLM -> build the image -> train -> publish the adapter to S3 -> start vLLM with base + ft.
# Extra arguments go to train.py, e.g. `pipeline/train.sh --max-steps 20` for a smoke run.
set -euo pipefail
cd "$(dirname "$0")/.."
source /opt/w2/host.env
TAG=bos-llm-train:$(cat pipeline/Dockerfile pipeline/requirements-train.txt | sha256sum | cut -c1-12)

docker image inspect "$TAG" >/dev/null 2>&1 || docker build -t "$TAG" pipeline
(cd serving && docker compose stop vllm) || true
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv

mkdir -p results/train
docker run --rm --gpus all --ipc host \
  -v "$PWD":/work -v /opt/w2/adapters:/adapters -v /opt/w2/hf-cache:/root/.cache/huggingface \
  "$TAG" python pipeline/train.py "$@" | tee -a results/train/last-run.log

v=$(readlink /opt/w2/adapters/current)
aws s3 sync "/opt/w2/adapters/$v" "s3://$ARTIFACT_BUCKET/w2/adapters/$v/" --only-show-errors
mkdir -p results/adapters
cp "/opt/w2/adapters/$v/VERSION.json" "results/adapters/$v.json"
(cd /opt/w2/adapters/$v && sha256sum adapter_model.* adapter_config.json) > "results/adapters/$v.sha256"
echo "adapter $v published to s3://$ARTIFACT_BUCKET/w2/adapters/$v/"

(cd serving && docker compose up -d vllm litellm)
