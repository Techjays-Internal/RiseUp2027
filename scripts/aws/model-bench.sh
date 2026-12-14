#!/usr/bin/env bash
# Run the benchmark on the serving host (llmops/bench/host-bench.sh through SSM), then download
# the raw results into llmops/results/raw/<stamp>/ and rebuild llmops/results/RESULTS.md.
#   scripts/aws/model-bench.sh [quality-limit] [models] [stamp]      (make bos-staging-model-bench)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
# shellcheck disable=SC1091
source "$ROOT/config.aws.env"
export AWS_PROFILE AWS_REGION
mkdir -p "$ROOT/evidence/deploys"
log="$ROOT/evidence/deploys/bos-staging-model-bench-$(date -u +%Y%m%dT%H%M%SZ).log"
"$ROOT/scripts/aws/run-on-host.sh" bos staging-model "$ROOT/llmops/bench/host-bench.sh" "$ARTIFACT_BUCKET" "${1:-0}" "${2:-}" "${3:-}" | tee "$log"
s3=$(grep -o 's3://[^ ]*/results/[0-9TZ]*/' "$log" | tail -1)
stamp=$(basename "$s3")
aws s3 cp --recursive --only-show-errors "$s3" "$ROOT/llmops/results/raw/$stamp/"   # an S3 reader: the laptop, not the host
echo "raw results: llmops/results/raw/$stamp/"
cd "$ROOT/llmops" && .venv/bin/python bench/tables.py
