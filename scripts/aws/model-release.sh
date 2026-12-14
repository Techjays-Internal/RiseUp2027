#!/usr/bin/env bash
# Ship model serving to the bos-staging-model host:
#   1. upload the versioned model files + manifest (llmops/.cache/release, from finetune/export.py),
#      skipping any file already in the bucket with the same name (names carry the content hash)
#   2. bundle llmops/serving + llmops/gateway and upload it
#   3. run llmops/serving/host-up.sh on the host through SSM: verify sha256, start, smoke test
# The log lands in evidence/deploys/.
#
#   scripts/aws/model-release.sh            (make bos-staging-model-release)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
NAME=bos-staging-model
# shellcheck disable=SC1091
source "$ROOT/config.aws.env"
export AWS_PROFILE AWS_REGION
: "${ARTIFACT_BUCKET:?set ARTIFACT_BUCKET in config.aws.env}"
[[ "$AWS_PROFILE" != "default" ]] || { echo "refusing the default profile"; exit 1; }
[[ "$(aws sts get-caller-identity --query Account --output text)" == "$AWS_ACCOUNT_ID" ]] || { echo "wrong account"; exit 1; }

REL="$ROOT/llmops/.cache/release"
[[ -f "$REL/manifest.json" ]] || { echo "no model release: run make llm-finetune first"; exit 1; }

echo "== model files -> s3://$ARTIFACT_BUCKET/$NAME/models/"
have=$( (aws s3 ls "s3://$ARTIFACT_BUCKET/$NAME/models/" || true) | awk '{print $4}')   # empty on the first release
for f in "$REL"/*.gguf "$REL"/adapter-*; do
  n=$(basename "$f")
  if grep -qx "$n" <<<"$have"; then echo "  $n already there"; else
    echo "  uploading $n ($(du -h "$f" | cut -f1))"; aws s3 cp --only-show-errors "$f" "s3://$ARTIFACT_BUCKET/$NAME/models/$n"; fi
done
aws s3 cp --only-show-errors "$REL/manifest.json" "s3://$ARTIFACT_BUCKET/$NAME/models/manifest.json"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
stage=$(mktemp -d)
mkdir -p "$stage/serving" "$stage/gateway" "$stage/bench"
cp "$ROOT/llmops/serving/compose.yml" "$stage/serving/"
cp "$ROOT/llmops/bench/bench.py" "$ROOT/llmops/.cache/data/heldout.jsonl" "$stage/bench/"
cp "$ROOT/llmops/gateway/"{gateway.py,routes.yaml,requirements.txt,Dockerfile} "$stage/gateway/"
key="$NAME/release-$stamp.tgz"
COPYFILE_DISABLE=1 tar --no-mac-metadata --no-xattrs -czf "$stage.tgz" -C "$stage" .
aws s3 cp --only-show-errors "$stage.tgz" "s3://$ARTIFACT_BUCKET/$key"
echo "== bundle s3://$ARTIFACT_BUCKET/$key"

mkdir -p "$ROOT/evidence/deploys"
out="$ROOT/evidence/deploys/$NAME-$stamp.log"
"$ROOT/scripts/aws/run-on-host.sh" bos staging-model "$ROOT/llmops/serving/host-up.sh" \
  "$ARTIFACT_BUCKET" "$key" | tee "$out"
echo "log: ${out#"$ROOT"/}"
