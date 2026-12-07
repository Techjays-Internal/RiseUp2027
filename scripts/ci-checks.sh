#!/usr/bin/env bash
# Quality gate: formatting, validation of every module, stack and env, then linters if installed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export TF_PLUGIN_CACHE_DIR="${TF_PLUGIN_CACHE_DIR:-$HOME/.terraform.d/plugin-cache}"
mkdir -p "$TF_PLUGIN_CACHE_DIR"

echo "== terraform fmt"
terraform fmt -check -recursive -diff

# Offline means offline: no AWS or Google credentials can be picked up (on the lead's laptop the
# default AWS profile is a client's account), and a separate data dir so a root already connected
# to its real S3 state by scripts/aws/tf.sh is validated without touching that state.
export AWS_PROFILE= AWS_CONFIG_FILE=/dev/null AWS_SHARED_CREDENTIALS_FILE=/dev/null
export AWS_ACCESS_KEY_ID= AWS_SECRET_ACCESS_KEY= AWS_SESSION_TOKEN= AWS_EC2_METADATA_DISABLED=true
export TF_DATA_DIR=.terraform-ci

echo "== terraform validate"
dirs=$(find modules stacks envs bootstrap bootstrap-aws -name '*.tf' -not -path '*/.terraform/*' -not -path '*/.terraform-ci/*' -not -path 'envs/_template/*' -exec dirname {} \; | sort -u)
for d in $dirs; do
  printf '  %-40s ' "$d"
  (cd "$d" && terraform init -backend=false -input=false >/dev/null && terraform validate -no-color >/dev/null) && echo ok || { echo FAIL; (cd "$d" && terraform validate -no-color); exit 1; }
done

if command -v tflint >/dev/null; then
  echo "== tflint"; tflint --init >/dev/null; tflint --recursive
else
  echo "== tflint not installed, skipped (brew install tflint)"
fi

if command -v checkov >/dev/null; then
  echo "== checkov"; checkov -d . --framework terraform --quiet --compact
else
  echo "== checkov not installed, skipped (pipx install checkov)"
fi
