#!/usr/bin/env bash
# deploy: the single entry point for a BOS environment in YOUR SANDBOX (make deploy-<env>, destroy-<env>, plan-<env>).
#
#   scripts/deploy.sh <env> plan          preflight -> fmt/validate -> plan -> gates -> review + cost
#   scripts/deploy.sh <env> deploy        plan ... -> YOUR APPROVAL -> apply exactly that plan -> smoke check
#   scripts/deploy.sh <env> plan-destroy  the same for a destroy plan
#   scripts/deploy.sh <env> destroy       destroy plan ... -> YOUR APPROVAL -> apply exactly that plan
#   scripts/deploy.sh <env> apply         approve and apply the existing .plans/<env>.tfplan
#   scripts/deploy.sh <env> output        the environment's outputs
#
# <env> is any folder under envs/ with a terraform.tfvars (dev, staging, preview, ...).
# Approval is typing "<env> <first 8 characters of the plan's SHA-256>": you approve one specific plan, not "yes".
# Nothing is ever auto-approved. In CI (CI=true) the GitHub environment's required reviewer approves, and the plan file
# must have the SHA-256 the plan job published (BOS_APPROVED_PLAN_SHA256).
# Sanitised evidence of every run goes to evidence/deployments/<UTC time>-<env>-<mode>/.
set -euo pipefail

usage() { sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
[ $# -eq 2 ] || usage
ENV_NAME=$1
ACTION=$2
# shellcheck source=envs.sh
. "$(dirname "$0")/envs.sh"
require_env "$ENV_NAME" # any envs/<name>/ with a terraform.tfvars
case "$ACTION" in plan | deploy | plan-destroy | destroy | apply | output) ;; *) usage ;; esac

REPO=$(cd "$(dirname "$0")/.." && pwd)
ROOT="$REPO/envs/$ENV_NAME"
PLANS="$REPO/.plans"
PLAN="$PLANS/$ENV_NAME.tfplan"
PYTHON=${PYTHON:-}
if [ -z "$PYTHON" ]; then python3 -c "" >/dev/null 2>&1 && PYTHON=python3 || PYTHON=python; fi # python3 can be a Windows Store stub
export PYTHONUTF8=1
mkdir -p "$PLANS"

# shellcheck source=preflight.sh
. "$REPO/scripts/preflight.sh"

tf() { terraform -chdir="$ROOT" "$@"; }
sanitize() { "$PYTHON" "$REPO/scripts/sanitize.py"; }
checkov_cmd() { if command -v checkov >/dev/null 2>&1; then checkov "$@"; else "$PYTHON" -m checkov.main "$@"; fi; }

init() {
  [ -f "$ROOT/backend.hcl" ] || {
    echo "no envs/$ENV_NAME/backend.hcl: copy backend.hcl.example and put in the bucket from 'make bootstrap-output'" >&2
    exit 1
  }
  tf init -input=false -reconfigure -backend-config=backend.hcl >/dev/null
}

evidence_dir() { # one folder per run, created on first use
  if [ -z "${EVIDENCE:-}" ]; then
    EVIDENCE="$REPO/evidence/deployments/$(date -u +%Y%m%dT%H%M%SZ)-$ENV_NAME-$1"
    mkdir -p "$EVIDENCE"
  fi
}

plan() {
  local mode=$1 # create or destroy
  preflight "$ENV_NAME"
  evidence_dir "$mode"

  echo
  echo "== Format and validate"
  terraform fmt -check -recursive "$REPO/envs" "$REPO/modules" >/dev/null || { echo "terraform fmt found unformatted files: run 'terraform fmt -recursive'" >&2; exit 1; }
  init
  tf validate -no-color | tee "$EVIDENCE/validate.txt"

  echo
  echo "== Plan ($mode)"
  local flags=(-input=false -lock-timeout=120s -out="$PLAN")
  [ "$mode" = destroy ] && flags+=(-destroy)
  rm -f "$PLAN" "$PLANS/$ENV_NAME".{json,txt,sha256,mode}
  tf plan "${flags[@]}"
  tf show -no-color "$PLAN" >"$PLANS/$ENV_NAME.txt"
  tf show -json "$PLAN" >"$PLANS/$ENV_NAME.json"
  echo "$mode" >"$PLANS/$ENV_NAME.mode"
  sanitize <"$PLANS/$ENV_NAME.txt" >"$EVIDENCE/plan.txt"

  echo
  echo "== Policy gates"
  if ! "$PYTHON" "$REPO/policies/guard.py" "$PLANS/$ENV_NAME.json" | tee "$EVIDENCE/guard.txt"; then
    echo "the guard failed the plan: nothing will be applied" >&2
    exit 1
  fi
  if [ "$mode" = create ]; then
    if ! checkov_cmd -f "$PLANS/$ENV_NAME.json" --framework terraform_plan \
      --external-checks-dir "$REPO/policies/checkov" --repo-root-for-plan-enrichment "$REPO" \
      --config-file "$REPO/policies/checkov-plan.yaml" --compact --quiet -o cli 2>&1 | sanitize | tee "$EVIDENCE/checkov.txt"; then
      echo "checkov failed the plan: nothing will be applied" >&2
      exit 1
    fi
  fi

  echo
  echo "== Plan review"
  "$PYTHON" "$REPO/scripts/plan_summary.py" "$PLANS/$ENV_NAME.json"
  "$PYTHON" "$REPO/scripts/plan_summary.py" "$PLANS/$ENV_NAME.json" --markdown | sanitize >"$EVIDENCE/summary.md"
  if [ "$mode" = create ]; then
    echo
    "$PYTHON" "$REPO/scripts/cost_estimate.py" "$PLANS/$ENV_NAME.json"
    "$PYTHON" "$REPO/scripts/cost_estimate.py" "$PLANS/$ENV_NAME.json" --markdown >"$EVIDENCE/cost.md"
  fi
  sha256sum "$PLAN" | cut -d' ' -f1 >"$PLANS/$ENV_NAME.sha256"
  cp "$PLANS/$ENV_NAME.sha256" "$EVIDENCE/plan.sha256"
  echo
  echo "plan file: .plans/$ENV_NAME.tfplan"
  echo "sha256:    $(cat "$PLANS/$ENV_NAME.sha256")"
  echo "evidence:  ${EVIDENCE#"$REPO"/}/"
}

approve_and_apply() {
  [ -f "$PLAN" ] || { echo "no plan at .plans/$ENV_NAME.tfplan: run 'make plan-$ENV_NAME' first" >&2; exit 1; }
  local sha mode answer
  sha=$(sha256sum "$PLAN" | cut -d' ' -f1)
  mode=$(cat "$PLANS/$ENV_NAME.mode")
  [ "$sha" = "$(cat "$PLANS/$ENV_NAME.sha256")" ] || { echo "the plan file changed after it was reviewed: plan again" >&2; exit 1; }
  preflight "$ENV_NAME" # credentials may have changed since the plan
  evidence_dir "$mode"

  if [ "${CI:-}" = true ]; then
    [ "${BOS_APPROVED_PLAN_SHA256:-}" = "$sha" ] || { echo "plan sha256 $sha is not the approved ${BOS_APPROVED_PLAN_SHA256:-<none>}" >&2; exit 1; }
    echo "approved in GitHub environment bos-$ENV_NAME by its required reviewer (plan $sha)"
  else
    echo
    if [ "$mode" = destroy ]; then
      echo "You are about to DESTROY BOS $ENV_NAME (plan ${sha:0:12}). The state bucket is protected and stays."
    else
      echo "You are about to apply BOS $ENV_NAME (plan ${sha:0:12}). Check the cost estimate above."
    fi
    echo "Read .plans/$ENV_NAME.txt first. Type '$ENV_NAME ${sha:0:8}' to approve, anything else to stop."
    read -r -p "> " answer || answer="" # no terminal or EOF: not approved
    [ "$answer" = "$ENV_NAME ${sha:0:8}" ] || { echo "not approved: nothing applied"; exit 1; }
  fi
  local who=${GITHUB_ACTOR:-$(whoami)}
  printf '%s\t%s\t%s\t%s\t%s\n' "$(date -u +%FT%TZ)" "$ENV_NAME" "$mode" "$sha" "$who" >>"$PLANS/approvals.log"
  printf 'approved %s %s plan %s at %s by %s\n' "$ENV_NAME" "$mode" "$sha" "$(date -u +%FT%TZ)" "$who" >"$EVIDENCE/approval.txt"

  init
  # Exactly the reviewed plan; Terraform refuses it if the state moved since.
  if ! tf apply -input=false -lock-timeout=120s -no-color "$PLAN" 2>&1 | sanitize | tee "$EVIDENCE/apply.txt"; then
    echo "apply failed: see ${EVIDENCE#"$REPO"/}/apply.txt" >&2
    exit 1
  fi
  rm -f "$PLAN"

  if [ "$mode" = create ]; then
    tf output -no-color | sanitize >"$EVIDENCE/outputs.txt"
    smoke
  else
    echo "destroyed. Left on purpose: the state bucket, any final/DLM snapshots (delete by hand when done, README: Cost)."
  fi
}

smoke() { # the host registers with SSM (no SSH anywhere); BOS readiness is 'make app-preflight-<env>'
  local id status="" i
  id=$(tf output -raw instance_id)
  echo
  echo "== Smoke check: waiting for $id to register with Session Manager (up to 10 min)"
  for i in $(seq 1 40); do
    status=$(aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$id" \
      --query 'InstanceInformationList[0].PingStatus' --output text 2>/dev/null || true)
    [ "$status" = Online ] && break
    sleep 15
  done
  echo "SSM ping status: ${status:-unknown}" | tee "$EVIDENCE/smoke.txt"
  if [ "$status" = Online ]; then
    echo "next: 'make app-preflight-$ENV_NAME' once first boot finishes (about 5 minutes of package installs)"
  else
    echo "not Online yet: first boot may still be running. Retry with 'make app-preflight-$ENV_NAME'." >&2
  fi
}

case "$ACTION" in
  plan) plan create ;;
  plan-destroy) plan destroy ;;
  deploy) plan create && approve_and_apply ;;
  destroy) plan destroy && approve_and_apply ;;
  apply) approve_and_apply ;;
  output) preflight "$ENV_NAME" >/dev/null && init && tf output ;;
esac
