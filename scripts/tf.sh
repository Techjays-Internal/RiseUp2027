#!/usr/bin/env bash
# Plan, review, approve, apply: the person approves the exact plan file that gets applied.
#   scripts/tf.sh plan    <bootstrap|gpu>          write the plan and its review to evidence/plans/
#   scripts/tf.sh destroy <bootstrap|gpu>          same, for a destroy plan
#   APPROVED_BY=<name> scripts/tf.sh apply <bootstrap|gpu> <plan-id>   apply that plan, logged
source "$(dirname "$0")/lib.sh"
ACTION=${1:?plan|destroy|apply}; STACK=${2:?bootstrap|gpu}
DIR=infra/$STACK; [ -d "$DIR" ] || die "no stack $STACK"
mkdir -p evidence/plans evidence/approvals
export TF_IN_AUTOMATION=1 TF_VAR_aws_account_id="$AWS_ACCOUNT_ID" TF_VAR_region="$AWS_REGION"
if [ "$STACK" = gpu ]; then
  : "${STATE_BUCKET:?run bootstrap first}" "${ARTIFACT_BUCKET:?run bootstrap first}"
  export TF_VAR_artifact_bucket="$ARTIFACT_BUCKET" TF_VAR_alert_emails="${ALERT_EMAILS:-[]}"
  terraform -chdir="$DIR" init -input=false -reconfigure \
    -backend-config="bucket=$STATE_BUCKET" -backend-config="key=w2/gpu.tfstate" \
    -backend-config="region=$AWS_REGION" -backend-config="use_lockfile=true" -backend-config="encrypt=true" >/dev/null
else
  terraform -chdir="$DIR" init -input=false >/dev/null
fi

case "$ACTION" in
plan|destroy)
  id="$STACK-$ACTION-$(date -u +%Y%m%dT%H%M%SZ)"
  flag=""; [ "$ACTION" = destroy ] && flag="-destroy"
  terraform -chdir="$DIR" plan -input=false $flag -out="../../evidence/plans/$id.tfplan" >/dev/null
  terraform -chdir="$DIR" show -no-color "../../evidence/plans/$id.tfplan" > "evidence/plans/$id.plan.txt"
  terraform -chdir="$DIR" show -json "../../evidence/plans/$id.tfplan" > "evidence/plans/$id.json"
  {
    echo "Plan $id  account $AWS_ACCOUNT_ID  region $AWS_REGION  $(date -u)"
    jq -r '[.resource_changes[]? | .change.actions | join("+")] | group_by(.) | map("\(.[0]): \(length)") | .[]' "evidence/plans/$id.json"
    echo "--- needs a careful look:"
    jq -r '.resource_changes[]? | select(.change.actions | index("delete")) | "DESTROY/REPLACE  \(.address)"' "evidence/plans/$id.json"
    jq -r '.resource_changes[]? | select(.type=="aws_security_group") | select([.change.after.ingress[]?.cidr_blocks[]?] | index("0.0.0.0/0")) | "OPEN INGRESS  \(.address)"' "evidence/plans/$id.json"
    jq -r '.resource_changes[]? | select(.type=="aws_s3_bucket_public_access_block") | select(.change.after.block_public_acls==false or .change.after.restrict_public_buckets==false) | "PUBLIC BUCKET  \(.address)"' "evidence/plans/$id.json"
    echo "--- end"
  } | tee "evidence/plans/$id.review.txt"
  rm -f "evidence/plans/$id.json"
  echo; echo "Read evidence/plans/$id.plan.txt, then:  APPROVED_BY=<you> scripts/tf.sh apply $STACK $id"
  ;;
apply)
  id=${3:?plan id}; plan="evidence/plans/$id.tfplan"
  [ -f "$plan" ] || die "no plan $id"
  : "${APPROVED_BY:?set APPROVED_BY to the person who read the plan}"
  h=$(sha256sum "$plan" | cut -c1-16)
  echo "$(date -u +%FT%TZ) approved=$APPROVED_BY plan=$id sha256=$h account=$AWS_ACCOUNT_ID" | tee -a "evidence/approvals/$STACK.log"
  terraform -chdir="$DIR" apply -input=false "../../$plan" 2>&1 | tee "evidence/plans/$id.apply.log"
  echo "$(date -u +%FT%TZ) applied plan=$id" >> "evidence/approvals/$STACK.log"
  if [ "$STACK" = bootstrap ] && [[ "$id" == *-plan-* ]]; then
    sb=$(terraform -chdir="$DIR" output -raw state_bucket); ab=$(terraform -chdir="$DIR" output -raw artifact_bucket)
    sed -i "s|^STATE_BUCKET=.*|STATE_BUCKET=$sb|; s|^ARTIFACT_BUCKET=.*|ARTIFACT_BUCKET=$ab|" config.env
    echo "config.env updated with $sb and $ab"
  fi
  ;;
*) die "unknown action $ACTION" ;;
esac
