#!/usr/bin/env bash
# Single-click for one AWS environment, with a human approval in the middle.
#
#   scripts/aws/tf.sh plan    <app> <env>   plan only; writes the plan and its review summary
#   scripts/aws/tf.sh up      <app> <env>   plan -> show -> approve -> apply exactly that plan
#   scripts/aws/tf.sh down    <app> <env>   destroy plan -> show -> typed approval -> apply it
#
# Guards, before Terraform runs: the AWS profile is named (never "default", which is a
# client's account on the lead's laptop), the signed-in account is the sandbox in
# config.aws.env, and it is neither BOS's production account nor that client's.
# Every approval is appended to evidence/approvals/<app>-<env>.log with the plan's sha256.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
die() { echo "error: $*" >&2; exit 1; }

ACTION="${1:-}"; APP="${2:-}"; ENV="${3:-}"
[[ "$ACTION" =~ ^(plan|up|down)$ && -n "$APP" && -n "$ENV" ]] || die "usage: tf.sh plan|up|down <app> <env>"
DIR="$ROOT/envs/$APP/$ENV"
[[ -d "$DIR" ]] || die "envs/$APP/$ENV not found"

# ---------------------------------------------------------------- config and account guard
[[ -f "$ROOT/config.aws.env" ]] || die "config.aws.env missing: copy config.aws.env.example and fill it in"
# shellcheck disable=SC1091
source "$ROOT/config.aws.env"
: "${AWS_PROFILE:?set AWS_PROFILE in config.aws.env}"
: "${AWS_ACCOUNT_ID:?set AWS_ACCOUNT_ID in config.aws.env}"
: "${AWS_REGION:=us-east-1}"
: "${STATE_BUCKET:=bos-tfstate-$AWS_ACCOUNT_ID-$AWS_REGION}"
export AWS_PROFILE AWS_REGION

# BOS production, plus any accounts listed locally in config.aws.env (FORBIDDEN_ACCOUNT_IDS, never
# committed: on the lead's laptop the default profile is a client's account).
FORBIDDEN="851725643801 ${FORBIDDEN_ACCOUNT_IDS:-}"
[[ "$AWS_PROFILE" != "default" ]] || die "AWS_PROFILE=default is a client's account on this machine. Use the sandbox profile."
for bad in $FORBIDDEN; do [[ "$AWS_ACCOUNT_ID" != "$bad" ]] || die "AWS_ACCOUNT_ID $bad is not a sandbox account"; done
actual=$(aws sts get-caller-identity --query Account --output text 2>/dev/null) || die "cannot sign in with profile $AWS_PROFILE"
[[ "$actual" == "$AWS_ACCOUNT_ID" ]] || die "profile $AWS_PROFILE is account $actual, config.aws.env says $AWS_ACCOUNT_ID"
for bad in $FORBIDDEN; do [[ "$actual" != "$bad" ]] || die "signed in to $actual, which is not a sandbox account"; done
who=$(aws sts get-caller-identity --query Arn --output text)

export TF_VAR_aws_account_id="$AWS_ACCOUNT_ID" TF_VAR_region="$AWS_REGION"
[[ -n "${ALERT_EMAILS:-}" ]] && export TF_VAR_alert_emails="$ALERT_EMAILS"
[[ -n "${ARTIFACT_BUCKET:-}" ]] && export TF_VAR_artifact_bucket="$ARTIFACT_BUCKET"
[[ -n "${GITHUB_SUBJECT_DEV:-}" && "$ENV" == "dev" ]] && export TF_VAR_github_subject="$GITHUB_SUBJECT_DEV"
[[ -n "${GITHUB_SUBJECT_STAGING:-}" && "$ENV" == "staging" ]] && export TF_VAR_github_subject="$GITHUB_SUBJECT_STAGING"

# ---------------------------------------------------------------- plan
cd "$DIR"
terraform init -input=false -reconfigure \
  -backend-config="bucket=$STATE_BUCKET" \
  -backend-config="key=$APP/$ENV/terraform.tfstate" \
  -backend-config="region=$AWS_REGION" \
  -backend-config="use_lockfile=true" \
  -backend-config="encrypt=true" >/dev/null
terraform validate -no-color >/dev/null

if [[ "$ACTION" == "down" ]]; then
  # A protected host can't be terminated: Terraform would fail halfway through the destroy.
  protected=$(terraform show -json 2>/dev/null | jq '[.values.root_module.child_modules[]?.resources[]? | select(.type == "aws_instance" and .values.disable_api_termination == true)] | length' 2>/dev/null || echo 0)
  if [[ "${protected:-0}" -gt 0 ]]; then
    die "termination protection is on for $APP-$ENV. Set termination_protection = false in envs/$APP/$ENV/main.tf, run 'tf.sh up $APP $ENV' (an approved change), then 'tf.sh down $APP $ENV'."
  fi
fi
destroy_flag=(); [[ "$ACTION" == "down" ]] && destroy_flag=(-destroy)
terraform plan -input=false -lock-timeout=120s ${destroy_flag[@]+"${destroy_flag[@]}"} -out=tfplan -no-color > plan.txt || { cat plan.txt; exit 1; }
terraform show -json tfplan > plan.json
sha=$(shasum -a 256 tfplan | cut -d' ' -f1)
stamp=$(date -u +%Y%m%dT%H%M%SZ)

# Evidence: the plan text (Terraform masks sensitive values; our secrets are write-only and
# never appear) and the review summary, committed for the evaluator, who has no cloud.
evid="$ROOT/evidence/plans/$APP-$ENV-$ACTION-$stamp"
# Evidence is committed: replace every alert address (ALERT_EMAILS, kept out of git) with a placeholder.
redact() {
  ALERT_EMAILS="${ALERT_EMAILS:-}" python3 -c '
import json, os, sys
text = sys.stdin.read()
for addr in json.loads(os.environ.get("ALERT_EMAILS") or "[]"):
    text = text.replace(addr, "<alert-email>")
sys.stdout.write(text)'
}
redact < plan.txt > "$evid.plan.txt"
"$ROOT/scripts/aws/plan-review.sh" plan.json | redact | tee "$evid.review.txt"

[[ "$ACTION" == "plan" ]] && { echo; echo "Plan saved: ${evid#$ROOT/}.plan.txt"; exit 0; }

# ---------------------------------------------------------------- approval
changes=$(jq '[.resource_changes[]? | select(.change.actions != ["no-op"] and .change.actions != ["read"])] | length' plan.json)
[[ "$changes" -gt 0 ]] || { echo "No changes: $APP-$ENV is up to date."; exit 0; }
destroys=$(jq '[.resource_changes[]? | select(.change.actions | index("delete"))] | length' plan.json)

echo
echo "Account $actual as $who"
echo "Plan sha256 $sha"
if [[ "$destroys" -gt 0 ]]; then
  echo "This plan DESTROYS or REPLACES $destroys resource(s), listed above."
  read -r -p "Type 'destroy $APP-$ENV' to approve: " answer
  [[ "$answer" == "destroy $APP-$ENV" ]] || die "not approved; nothing applied"
fi
read -r -p "Apply exactly this plan to $APP-$ENV? Type yes: " answer
[[ "$answer" == "yes" ]] || die "not approved; nothing applied"

printf '%s\t%s\t%s\t%s\tchanges=%s\tdestroys=%s\tplan_sha256=%s\n' \
  "$stamp" "$ACTION" "$APP-$ENV" "$who" "$changes" "$destroys" "$sha" >> "$ROOT/evidence/approvals/$APP-$ENV.log"

# Apply the saved plan file: exactly what was reviewed and approved, nothing re-planned.
terraform apply -input=false tfplan
rm -f tfplan
# apply prints the outputs itself
