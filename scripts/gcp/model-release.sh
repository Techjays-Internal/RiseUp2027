#!/usr/bin/env bash
# Ship the Week 2 model to Cloud Run (envs/bos/gcp-model must be applied once first):
#   1. upload the manifest's model files to the bucket (skipped when already there), check sizes
#   2. Cloud Build: the gateway image, and a mirror of the pinned llama.cpp server image
#      (Cloud Run can't pull from ghcr.io)
#   3. write their digests to envs/bos/gcp-model/images.auto.tfvars (git-ignored) and create
#      a demo key if there is none (llmops/.cache/gcp-demo-key, mode 600; only its hash deploys)
#   4. scripts/gcp/tf.sh up: the service, behind the usual typed approval
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PROJECT=riseup-devops-sandbox
DIR="$ROOT/envs/bos/gcp-model"
REL="$ROOT/llmops/.cache/release"
LLAMA_SRC="ghcr.io/ggml-org/llama.cpp@sha256:e8da32ac2b1806db0afa27c50874d474cd8576437e452da17173991540b4dd41"
export CLOUDSDK_CORE_PROJECT="$PROJECT"
[[ -f "$REL/manifest.json" ]] || { echo "no model release: make llm-finetune first"; exit 1; }
bucket=$(cd "$DIR" && terraform output -raw bucket)
registry=$(cd "$DIR" && terraform output -raw registry)

echo "== models -> gs://$bucket"
for f in $(python3 -c "import json;print(' '.join(v['file'] for v in json.load(open('$REL/manifest.json'))['files'].values()))"); do
  local_size=$(stat -f%z "$REL/$f")
  remote_size=$(gcloud storage objects describe "gs://$bucket/$f" --format='value(size)' 2>/dev/null || true)
  if [[ "$remote_size" == "$local_size" ]]; then echo "  $f already there"; else
    echo "  uploading $f ($(du -h "$REL/$f" | cut -f1))"; gcloud storage cp --quiet "$REL/$f" "gs://$bucket/$f"; fi
done
gcloud storage cp --quiet "$REL/manifest.json" "gs://$bucket/manifest.json"

echo "== images (Cloud Build)"
stage=$(mktemp -d)
cp "$ROOT/llmops/gateway/"{gateway.py,routes.yaml,requirements.txt,Dockerfile} "$stage/"
cat > "$stage/cloudbuild.yaml" <<YAML
steps:
  - name: gcr.io/cloud-builders/docker
    args: [build, -t, $registry/gateway:latest, .]
  - name: gcr.io/cloud-builders/docker
    args: [pull, --platform, linux/amd64, $LLAMA_SRC]
  - name: gcr.io/cloud-builders/docker
    args: [tag, $LLAMA_SRC, $registry/llama-server:pinned]
images: [$registry/gateway:latest, $registry/llama-server:pinned]
YAML
gcloud builds submit "$stage" --config "$stage/cloudbuild.yaml" --region us-central1 --quiet 2>&1 | tail -3
gw=$(gcloud artifacts docker images describe "$registry/gateway:latest" --format='value(image_summary.fully_qualified_digest)')
ll=$(gcloud artifacts docker images describe "$registry/llama-server:pinned" --format='value(image_summary.fully_qualified_digest)')
printf 'gateway_image = "%s"\nllama_image   = "%s"\n' "$gw" "$ll" > "$DIR/images.auto.tfvars"
echo "  gateway: $gw"; echo "  llama:   $ll"

key="$ROOT/llmops/.cache/gcp-demo-key"
[[ -f "$key" ]] || { (umask 077; python3 -c 'import secrets;print(secrets.token_urlsafe(32),end="")' > "$key"); echo "== new demo key in llmops/.cache/gcp-demo-key (git-ignored)"; }

echo "== service"
"$ROOT/scripts/gcp/tf.sh" up
