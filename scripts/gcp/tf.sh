#!/usr/bin/env bash
# GCP counterpart of scripts/aws/tf.sh, for envs/bos/gcp-model:
#   scripts/gcp/tf.sh plan|up|down
# Project guard (riseup-devops-sandbox only, and gcloud must be signed in), a saved plan, a
# summary, a typed approval (plus "destroy bos-gcp-model" when anything is deleted), apply
# exactly that plan file, and an approval line with the plan's sha256 in evidence/approvals/.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ACTION="${1:?usage: tf.sh plan|up|down}"
PROJECT=riseup-devops-sandbox
DIR="$ROOT/envs/bos/gcp-model"
die() { echo "error: $*" >&2; exit 1; }
[[ "$ACTION" =~ ^(plan|up|down)$ ]] || die "usage: tf.sh plan|up|down"

account=$(gcloud config get-value account 2>/dev/null)
[[ -n "$account" ]] || die "gcloud is not signed in: gcloud auth login"
gcloud projects describe "$PROJECT" --format='value(projectId)' >/dev/null 2>&1 \
  || die "can't read project $PROJECT as $account (gcloud auth login / application-default login?)"
export GOOGLE_CLOUD_PROJECT="$PROJECT" CLOUDSDK_CORE_PROJECT="$PROJECT"
export TF_VAR_project_id="$PROJECT"
export TF_VAR_invokers="[\"user:$account\"]"
key_file="$ROOT/llmops/.cache/gcp-demo-key"
[[ -f "$key_file" ]] && export TF_VAR_gateway_key_hashes="demo:$(shasum -a 256 < "$key_file" | cut -d' ' -f1)"

cd "$DIR"
terraform init -input=false >/dev/null
flag=(); [[ "$ACTION" == "down" ]] && flag=(-destroy)
terraform plan -input=false ${flag[@]+"${flag[@]}"} -out=tfplan -no-color > plan.txt || { cat plan.txt; exit 1; }
terraform show -json tfplan > plan.json
read -r adds changes destroys < <(python3 -c '
import json; p = json.load(open("plan.json")); a = c = d = 0
for r in p.get("resource_changes", []):
    acts = r["change"]["actions"]
    a += "create" in acts; d += "delete" in acts; c += acts == ["update"]
print(a, c, d)')
grep -E '^Plan:|No changes' plan.txt || true
python3 -c '
import json
for r in json.load(open("plan.json")).get("resource_changes", []):
    acts = r["change"]["actions"]
    if acts != ["no-op"]: print("  " + "/".join(acts).ljust(14), r["address"])'
stamp=$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$ROOT/evidence/plans" "$ROOT/evidence/approvals"
# Evidence is committed: the lead's account (the invoker in the plan) becomes a placeholder.
sed "s/${account//./\\.}/<lead-account>/g" plan.txt > "$ROOT/evidence/plans/bos-gcp-model-$ACTION-$stamp.plan.txt"
[[ "$ACTION" == "plan" ]] && exit 0
[[ "$adds$changes$destroys" == "000" ]] && { echo "Nothing to apply."; exit 0; }

if (( destroys > 0 )); then
  read -r -p "This deletes $destroys resource(s). Type 'destroy bos-gcp-model' to approve: " a
  [[ "$a" == "destroy bos-gcp-model" ]] || die "not approved; nothing applied"
fi
read -r -p "Apply exactly this plan to bos-gcp-model in $PROJECT? Type yes: " a
[[ "$a" == "yes" ]] || die "not approved; nothing applied"
sha=$(shasum -a 256 tfplan | cut -d' ' -f1)
printf '%s\t%s\tbos-gcp-model\t%s\tproject=%s\tadds=%s\tchanges=%s\tdestroys=%s\tplan_sha256=%s\n' \
  "$stamp" "$ACTION" "<lead-account>" "$PROJECT" "$adds" "$changes" "$destroys" "$sha" >> "$ROOT/evidence/approvals/bos-gcp-model.log"
terraform apply -input=false tfplan
terraform output
