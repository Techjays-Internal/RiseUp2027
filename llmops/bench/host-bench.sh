#!/usr/bin/env bash
# Runs ON the serving host, through SSM (make bos-staging-model-bench):
#   host-bench.sh <bucket> [quality-limit, 0 = every row] [models] [stamp]
#     models: comma list (default: all four); stamp: add to an earlier run's folder
# Quality: every held-out headline through each model. Load: closed-loop at concurrency 1, 4
# and 8, 200 requests per level, one model at a time. All through the gateway on 127.0.0.1:8088
# with the benchmark's own key. Raw JSONL goes to s3://<bucket>/bos-staging-model/results/<stamp>/.
set -euo pipefail
BUCKET="${1:?bucket}"; LIMIT="${2:-}"
MODELS="${3:-bos-finsent-base,bos-finsent-ft,gemini-3.8-flash,gemini-3.5-flash-lite}"; STAMP="${4:-}"
NAME=bos-staging-model
REL=/opt/bos-model/release
# shellcheck disable=SC1091
source /opt/salesops-v15/local/server.env
export AWS_DEFAULT_REGION=us-east-1
GATEWAY_KEY=$(aws ssm get-parameter --with-decryption --name "$BOS_SSM_PREFIX/GATEWAY_KEY_BENCH" --query Parameter.Value --output text)
export GATEWAY_KEY GATEWAY_URL=http://127.0.0.1:8088
stamp=${STAMP:-$(date -u +%Y%m%dT%H%M%SZ)}
out=/opt/bos-model/results/$stamp
mkdir -p "$out"
{
  echo "host: $(curl -s -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' http://169.254.169.254/latest/api/token | xargs -I{} curl -s -H 'X-aws-ec2-metadata-token: {}' http://169.254.169.254/latest/meta-data/instance-type)"
  echo "vcpus: $(nproc)  memory: $(free -g | awk '/Mem:/{print $2}') GB"
  echo "started: $(date -u +%Y%m%dT%H%M%SZ) for $MODELS"
  echo "models: $(python3 -c "import json;m=json.load(open('/opt/bos-model/models/manifest.json'));print({k: v['file'] for k, v in m['files'].items()})")"
  echo "client: on the serving host itself, through the gateway on 127.0.0.1:8088"
} | tee -a "$out/environment.txt"

B="python3 $REL/bench/bench.py"
H=$REL/bench/heldout.jsonl
[[ "$LIMIT" == "0" ]] && LIMIT=""
LIM=${LIMIT:+--limit $LIMIT}
local_models=$(tr ',' '\n' <<<"$MODELS" | { grep -v '^gemini' || true; } | paste -sd, -)
hosted_models=$(tr ',' '\n' <<<"$MODELS" | { grep '^gemini' || true; } | paste -sd, -)
# shellcheck disable=SC2086
[[ -z "$local_models" ]] || $B quality --models "$local_models" --heldout $H --out "$out" --workers 4 $LIM
# shellcheck disable=SC2086
[[ -z "$hosted_models" ]] || $B quality --models "$hosted_models" --heldout $H --out "$out" --workers 8 $LIM
$B load --models "$MODELS" --heldout $H --out "$out" --concurrency 1,4,8 --requests 200
docker stats --no-stream --format '{{.Name}} cpu={{.CPUPerc}} mem={{.MemUsage}}' | tee "$out/docker-stats.txt"

aws s3 cp --recursive --only-show-errors "$out" "s3://$BUCKET/$NAME/results/$stamp/"
echo "results: s3://$BUCKET/$NAME/results/$stamp/"
