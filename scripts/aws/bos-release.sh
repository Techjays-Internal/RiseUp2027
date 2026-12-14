#!/usr/bin/env bash
# Package BOS (the bos-v1.5 run recipe + the three service snapshots) and deploy it to one
# environment's host in local mode. No SSH and no GitHub access from the host: the bundle
# goes to the host's own folder in the artifacts bucket, and SSM runs the deploy.
#
#   scripts/aws/bos-release.sh <env>          dev or staging
#
# Sources (config.aws.env, defaults below): BOS_RECIPE_DIR, BOS_SERVICES_DIR.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ENV="${1:?usage: bos-release.sh <env>}"
# shellcheck disable=SC1091
source "$ROOT/config.aws.env"
: "${ARTIFACT_BUCKET:?set ARTIFACT_BUCKET in config.aws.env}"
RECIPE="${BOS_RECIPE_DIR:-$HOME/Downloads/bos-v1.5-bootcamp}"
SERVICES="${BOS_SERVICES_DIR:-$HOME/Downloads/bos-v1.5-services}"
export AWS_PROFILE AWS_REGION
[[ "$AWS_PROFILE" != "default" ]] || { echo "refusing the default profile"; exit 1; }
[[ "$(aws sts get-caller-identity --query Account --output text)" == "$AWS_ACCOUNT_ID" ]] || { echo "wrong account"; exit 1; }

stamp=$(date -u +%Y%m%dT%H%M%SZ)
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
# The bundle never carries real settings files: only *.example templates.
cp -R "$RECIPE" "$stage/bos-v1.5"
for repo in BOS-SalesOps bos-brain-v1.5 bos-memory-v1.5; do cp -R "$SERVICES/$repo" "$stage/$repo"; done
chmod -R u+w "$stage"
find "$stage" \( -name .git -o -name node_modules -o -name .venv -o -name __pycache__ \) -prune -exec rm -rf {} +
find "$stage" -name '.env' -delete
# macOS adds ._<name> AppleDouble files for extended attributes (quarantine, provenance).
# Alembic tried to load ._0001_*.py as a migration and failed on its null bytes (first dev release).
find "$stage" -name '._*' -delete
xattr -rc "$stage" 2>/dev/null || true
find "$stage" -path '*/env/*.env' -delete
COPYFILE_DISABLE=1 tar --no-mac-metadata --no-xattrs -czf "$stage.tgz" -C "$stage" bos-v1.5 BOS-SalesOps bos-brain-v1.5 bos-memory-v1.5
key="bos-$ENV/release-$stamp.tgz"
echo "bundle: $(du -h "$stage.tgz" | cut -f1), sha256 $(shasum -a 256 "$stage.tgz" | cut -c1-16)…"
aws s3 cp --only-show-errors "$stage.tgz" "s3://$ARTIFACT_BUCKET/$key"
rm -f "$stage.tgz"
echo "uploaded s3://$ARTIFACT_BUCKET/$key"

out="$ROOT/evidence/deploys/bos-$ENV-$stamp.log"
mkdir -p "$(dirname "$out")"
"$ROOT/scripts/aws/run-on-host.sh" bos "$ENV" "$ROOT/scripts/aws/host/bos-local-up.sh" \
  "$ARTIFACT_BUCKET" "$key" "/bos-$ENV" | tee "$out"
