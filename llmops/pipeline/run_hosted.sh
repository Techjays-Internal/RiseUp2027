#!/usr/bin/env bash
# Score the hosted Bedrock models: test set with 0 and 5 examples in the prompt, FiQA with 0.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PY:-${LLMOPS_VENV:-$HOME/.cache/infra-pilot/llmops-venv}/bin/python}"
export AWS_PROFILE="${AWS_PROFILE:-infra-pilot}" AWS_REGION="${AWS_REGION:-us-east-1}"
while read -r name model; do
  for run in "test 0" "test 5" "fiqa 0"; do
    set -- $run
    echo "== $(date '+%I:%M %p') $name $1 $2-shot"
    "$PY" score.py --backend bedrock --model "$model" --name "$name" --split "$1" --shots "$2" --concurrency 4
  done
done <<'MODELS'
nova-micro amazon.nova-micro-v1:0
nova-pro amazon.nova-pro-v1:0
qwen3-32b qwen.qwen3-32b-v1:0
MODELS
echo "== $(date '+%I:%M %p') done"
