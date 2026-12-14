#!/usr/bin/env bash
# Runs ON the model host: client traffic through the gateway, so gateway incidents show up in its
# metrics and logs. Uses the Week 2 benchmark client and the benchmark's own key.
#   traffic.sh <model> <concurrency> <requests> [key-param]   (key-param: BENCH by default, BRAIN for the Brain's key)
set -uo pipefail
MODEL="${1:?model}"; C="${2:?concurrency}"; N="${3:?requests}"; WHO="${4:-BENCH}"
export AWS_DEFAULT_REGION=us-east-1 GATEWAY_URL=http://127.0.0.1:8088
GATEWAY_KEY=$(aws ssm get-parameter --with-decryption --name "/bos-staging-model/GATEWAY_KEY_$WHO" --query Parameter.Value --output text)
export GATEWAY_KEY
python3 /opt/bos-model/release/bench/bench.py load --models "$MODEL" --heldout /opt/bos-model/release/bench/heldout.jsonl \
  --out /tmp/traffic --concurrency "$C" --requests "$N" 2>&1 | tail -2
python3 -c "
import json, collections
r = [json.loads(l) for l in open('/tmp/traffic/load-$MODEL-c$C.jsonl')]
print('status counts:', dict(collections.Counter(x['status'] for x in r)))"
