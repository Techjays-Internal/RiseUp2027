#!/usr/bin/env bash
# Init, validate and plan one environment. Writes tfplan and plan.json in the env dir,
# then prints the review summary. Never applies.
source "$(dirname "$0")/lib.sh"
require_app_env "$@"
load_config
[[ -d "$ENV_DIR" ]] || die "envs/$APP/$ENV not found. Run: make env APP=$APP ENV=$ENV"

cd "$ENV_DIR"

# Secrets listed by the agent must have a value before the plan can read them.
if [[ -f secrets.txt ]]; then
  missing=()
  while IFS= read -r sid; do
    [[ -z "$sid" || "$sid" == \#* ]] && continue
    gcloud secrets versions list "$sid" --project "${TF_VAR_secrets_project:-$PROJECT_ID}" --filter="state=ENABLED" \
      --format="value(name)" --limit=1 2>/dev/null | grep -q . || missing+=("$sid")
  done < secrets.txt
  if (( ${#missing[@]} )); then
    echo "Fill these secrets first (make secret ID=<id>):"; printf '  - %s\n' "${missing[@]}"; exit 1
  fi
fi

terraform init -input=false -upgrade=false \
  -backend-config="bucket=$STATE_BUCKET" \
  -backend-config="prefix=apps/$APP/$ENV" >/dev/null
terraform validate -no-color
terraform plan -input=false -lock-timeout=60s -out=tfplan -no-color > plan.txt || { cat plan.txt; exit 1; }
terraform show -json tfplan > plan.json
"$ROOT/scripts/plan-summary.sh" plan.json
