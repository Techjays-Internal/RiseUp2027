#!/usr/bin/env bash
# Week 2 local pipeline (Mac, low stress): for each model, fine-tune -> merge -> GGUF f16 + Q4_K_M,
# convert the untuned base model too, then score base Q4, fine-tuned f16 and fine-tuned Q4 on both test sets.
# One heavy step at a time. Log: llmops/work/pipeline.log
set -euo pipefail
cd "$(dirname "$0")"
PY="${PY:-${LLMOPS_VENV:-$HOME/.cache/infra-pilot/llmops-venv}/bin/python}"
MODELS="${MODELS:-qwen2.5-0.5b qwen2.5-1.5b qwen3-1.7b}"
if [ "$(uname -s)-$(uname -m)" != "Darwin-arm64" ]; then
  echo "MLX training needs an Apple Silicon Mac. On other machines train on SageMaker instead:" >&2
  echo "  $PY launch_sagemaker.py --model qwen2.5-1.5b" >&2
  exit 2
fi
for m in $MODELS; do
  think=no; [[ $m == qwen3* ]] && think=yes
  echo "== $(date '+%I:%M %p') $m: train"
  "$PY" train.py --model "$m"
  echo "== $(date '+%I:%M %p') $m: convert fine-tuned + base"
  "$PY" convert.py --model "$m" --keep-fused
  "$PY" convert.py --model "$m" --base
  echo "== $(date '+%I:%M %p') $m: score"
  ./score_local.sh "../work/gguf/$m-base-q4_k_m.gguf" "$m-base-q4" "$think"
  ./score_local.sh "../work/gguf/$m-f16.gguf" "$m-ft-f16" "$think"
  ./score_local.sh "../work/gguf/$m-q4_k_m.gguf" "$m-ft-q4" "$think"
  rm -f "../work/gguf/$m-base-f16.gguf"          # not needed after conversion; frees disk
done
echo "== $(date '+%I:%M %p') done"
