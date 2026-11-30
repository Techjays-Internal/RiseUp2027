#!/usr/bin/env bash
# offline-plan: a real `terraform plan` of a BOS environment with NO cloud account. Same modules, same root, same
# values; only the provider is told not to call AWS (fake keys, skip account lookup) and the backend is local.
# Every input that would need an AWS lookup is passed in instead (account ID, AMI), which the modules allow by design.
#
#   scripts/offline-plan.sh <env> [out-dir]     default out-dir: evidence/plans/<env>
#
# Writes plan.txt (human), plan.json (machine), summary.md (the review), cost.md (the estimate), checkov.txt (policy
# gate on the plan) and guard.txt. Nothing contacts AWS; this is what CI and a fresh clone run. It is NOT a substitute for planning against
# the sandbox before an apply: refreshes, real AMI IDs and IAM validation only happen there.
set -euo pipefail

ENV_NAME=${1:?usage: offline-plan.sh <env> [out-dir]}
REPO=$(cd "$(dirname "$0")/.." && pwd)
OUT=${2:-$REPO/evidence/plans/$ENV_NAME}
PYTHON=${PYTHON:-}
if [ -z "$PYTHON" ]; then python3 -c "" >/dev/null 2>&1 && PYTHON=python3 || PYTHON=python; fi  # python3 can be a Windows Store stub
# shellcheck source=envs.sh
. "$REPO/scripts/envs.sh"
require_env "$ENV_NAME"
mkdir -p "$OUT"

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
# Copy the roots and modules without any .terraform folders or state, keeping the relative module paths.
(cd "$REPO" && tar --exclude='.terraform' --exclude='*.tfstate*' --exclude='backend.hcl' -cf - modules envs compose) | tar -xf - -C "$WORK"
ROOT="$WORK/envs/$ENV_NAME"

cat >"$ROOT/zz_offline_override.tf" <<'HCL'
# Written by offline-plan.sh into a temporary copy only. Never commit a file like this to an environment.
terraform {
  backend "local" {}
}

provider "aws" {
  access_key                  = "offline-plan-no-aws"
  secret_key                  = "offline-plan-no-aws"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  skip_region_validation      = true
  # The real root pins allowed_account_ids to your sandbox; with no account to look up, the check cannot run here.
  allowed_account_ids = null
}
HCL

FAKE_ACCOUNT=000000000000
VARS=(
  -var "aws_account_id=$FAKE_ACCOUNT"
  -var "ami_id=ami-0offline0000000000"
  -var 'alarm_emails=["alerts@example.com"]'
  -var "github_repository=example-org/devops-infra-bos-deploy"
  -var "github_oidc_provider_arn=arn:aws:iam::$FAKE_ACCOUNT:oidc-provider/token.actions.githubusercontent.com"
  -var "permissions_boundary_arn=arn:aws:iam::$FAKE_ACCOUNT:policy/bos-workload-boundary"
)

# A persistent data dir per environment: providers are installed once, not copied on every run (slow on Windows).
export TF_DATA_DIR=${TF_DATA_DIR:-$HOME/.cache/bos-infra/tfdata-$ENV_NAME}
mkdir -p "$TF_DATA_DIR"
export TF_PLUGIN_CACHE_DIR=${TF_PLUGIN_CACHE_DIR:-$HOME/.terraform.d/plugin-cache}
mkdir -p "$TF_PLUGIN_CACHE_DIR"
# Unset any AWS credentials so nothing real can be used even by accident.
unset AWS_PROFILE AWS_DEFAULT_PROFILE AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
export AWS_CONFIG_FILE=/dev/null AWS_SHARED_CREDENTIALS_FILE=/dev/null

terraform -chdir="$ROOT" init -input=false -no-color >/dev/null
terraform -chdir="$ROOT" plan -input=false -no-color -lock=false -out=offline.tfplan "${VARS[@]}" >"$OUT/plan-run.txt"
terraform -chdir="$ROOT" show -no-color offline.tfplan >"$OUT/plan.txt"
terraform -chdir="$ROOT" show -json offline.tfplan >"$OUT/plan.json"

"$PYTHON" "$REPO/scripts/plan_summary.py" "$OUT/plan.json" --markdown >"$OUT/summary.md"
"$PYTHON" "$REPO/scripts/cost_estimate.py" "$OUT/plan.json" --markdown >"$OUT/cost.md"
"$PYTHON" "$REPO/policies/guard.py" "$OUT/plan.json" >"$OUT/guard.txt" 2>&1 || GUARD_FAIL=1

set +e
if command -v checkov >/dev/null 2>&1; then CHECKOV=(checkov); else CHECKOV=("$PYTHON" -m checkov.main); fi
PYTHONUTF8=1 "${CHECKOV[@]}" -f "$OUT/plan.json" --framework terraform_plan \
  --external-checks-dir "$REPO/policies/checkov" --repo-root-for-plan-enrichment "$REPO" \
      --config-file "$REPO/policies/checkov-plan.yaml" \
  --compact --quiet -o cli >"$OUT/checkov.txt" 2>&1
CHECKOV_RC=$?
set -e

echo "offline plan of $ENV_NAME: $(head -1 "$OUT/summary.md" | sed 's/\*\*//g')"
echo "  plan:    ${OUT#"$REPO"/}/plan.txt"
echo "  review:  ${OUT#"$REPO"/}/summary.md"
echo "  cost:    $(head -1 "$OUT/cost.md" | sed 's/\*\*//g')"
echo "  checkov: ${OUT#"$REPO"/}/checkov.txt ($([ $CHECKOV_RC = 0 ] && echo passed || echo FAILED))"
echo "  guard:   $(tail -1 "$OUT/guard.txt" | head -c 120)"
[ $CHECKOV_RC = 0 ] && [ -z "${GUARD_FAIL:-}" ]
