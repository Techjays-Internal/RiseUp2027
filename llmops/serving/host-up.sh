#!/usr/bin/env bash
# Runs ON the serving host, through SSM (scripts/aws/model-release.sh sends it).
#   host-up.sh <bucket> <release-key>
# Fetches the release bundle and the model files, checks the models' sha256 against the
# manifest, writes the gateway's .env from Parameter Store, starts the stack, waits for every
# model to be ready, and makes one request through the gateway.
set -euo pipefail
BUCKET="${1:?bucket}"; RELEASE="${2:?release key}"
NAME=bos-staging-model
for _ in $(seq 1 90); do [[ -f /var/log/bos-host-ready ]] && break; sleep 5; done
[[ -f /var/log/bos-host-ready ]] || { echo "host bootstrap never finished"; exit 1; }
# shellcheck disable=SC1091
source /opt/salesops-v15/local/server.env      # BOS_SSM_PREFIX, written by the host module
export AWS_DEFAULT_REGION=$(curl -s -X PUT -H "X-aws-ec2-metadata-token-ttl-seconds: 60" http://169.254.169.254/latest/api/token \
  | xargs -I{} curl -s -H "X-aws-ec2-metadata-token: {}" http://169.254.169.254/latest/meta-data/placement/region)

echo "== release $RELEASE"
rm -rf /opt/bos-model/release && mkdir -p /opt/bos-model/release /opt/bos-model/models
aws s3 cp --quiet "s3://$BUCKET/$RELEASE" /tmp/bos-model-release.tgz
tar -xzf /tmp/bos-model-release.tgz -C /opt/bos-model/release

echo "== models"
# The host may read objects but not list the bucket: fetch the manifest, then exactly the files it names.
aws s3 cp --quiet "s3://$BUCKET/$NAME/models/manifest.json" /opt/bos-model/models/manifest.json
for f in $(python3 -c "import json;print(' '.join(v['file'] for v in json.load(open('/opt/bos-model/models/manifest.json'))['files'].values()))"); do
  [[ -f "/opt/bos-model/models/$f" ]] || aws s3 cp --quiet "s3://$BUCKET/$NAME/models/$f" "/opt/bos-model/models/$f"
done
( cd /opt/bos-model/models && python3 - <<'PY'
import hashlib, json, pathlib
m = json.loads(pathlib.Path("manifest.json").read_text())
for role, f in m["files"].items():
    h = hashlib.sha256()
    with open(f["file"], "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    assert h.hexdigest() == f["sha256"], f"{f['file']}: sha256 mismatch"
    print(f"  {role}: {f['file']} {f['version']} sha256 ok")
PY
)
ln -sf "$(python3 -c "import json;print(json.load(open('/opt/bos-model/models/manifest.json'))['files']['base']['file'])")" /opt/bos-model/models/base.gguf
ln -sf "$(python3 -c "import json;print(json.load(open('/opt/bos-model/models/manifest.json'))['files']['ft']['file'])")" /opt/bos-model/models/ft.gguf

echo "== settings from $BOS_SSM_PREFIX (values never printed)"
get() { aws ssm get-parameter --with-decryption --name "$BOS_SSM_PREFIX/$1" --query Parameter.Value --output text; }
sha() { printf '%s' "$1" | sha256sum | cut -d' ' -f1; }
umask 077
{
  echo "GATEWAY_KEYS=brain:$(sha "$(get GATEWAY_KEY_BRAIN)"),bench:$(sha "$(get GATEWAY_KEY_BENCH)")"
  gem=$(get GEMINI_API_KEY)
  [[ "$gem" == "unset" ]] && echo "  GEMINI_API_KEY not filled: the gemini routes will fail until it is" >&2 || echo "GEMINI_API_KEY=$gem"
} > /opt/bos-model/release/serving/.env

echo "== start"
cd /opt/bos-model/release/serving
docker compose up -d --build --wait --wait-timeout 600 2>&1 | tail -5
for _ in $(seq 1 60); do curl -fs http://127.0.0.1:8088/health/ready >/dev/null && break; sleep 2; done
curl -s http://127.0.0.1:8088/health/ready; echo

echo "== one request through the gateway, in the Gemini format the Brain uses"
curl -s -H "x-goog-api-key: $(get GATEWAY_KEY_BENCH)" -H 'content-type: application/json' \
  http://127.0.0.1:8088/v1beta/models/bos-finsent-ft:generateContent \
  -d '{"systemInstruction":{"parts":[{"text":"Reply with exactly one word: bearish, bullish or neutral."}]},
       "contents":[{"role":"user","parts":[{"text":"Acme Corp beats estimates and raises full-year guidance"}]}],
       "generationConfig":{"temperature":0,"maxOutputTokens":4}}' | python3 -c "import json,sys;d=json.load(sys.stdin);print('  answer:',d['candidates'][0]['content']['parts'][0]['text'].strip(),'| tokens:',d['usageMetadata'])"
docker compose ps --format '{{.Name}} {{.Status}}'
echo "serving up: $RELEASE"
# The host's change log, which the triage agent reads (agentops/).
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) release: model serving deployed from $RELEASE" >> /var/log/bos-changes.log
