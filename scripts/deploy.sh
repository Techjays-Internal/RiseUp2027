#!/usr/bin/env bash
# Single-click deploy: plan, show the review, ask, then apply exactly the reviewed plan.
source "$(dirname "$0")/lib.sh"
require_app_env "$@"
load_config

"$ROOT/scripts/plan.sh" "$APP" "$ENV"
cd "$ENV_DIR"

changes=$(jq '[.resource_changes[] | select(.change.actions != ["no-op"] and .change.actions != ["read"])] | length' plan.json)
if [[ "$changes" -eq 0 ]]; then
  echo; echo "No changes. $APP-$ENV is up to date."
  exit 0
fi

# Manually created secrets must have a value, or Cloud Run fails to start the revision.
missing=()
while IFS= read -r sid; do
  [[ -z "$sid" ]] && continue
  if ! gcloud secrets versions list "$sid" --project "$PROJECT_ID" --filter="state=ENABLED" --format="value(name)" --limit=1 2>/dev/null | grep -q .; then
    missing+=("$sid")
  fi
done < <(jq -r '.planned_values.outputs.hand_filled_secrets.value // [] | .[]' plan.json)
if (( ${#missing[@]} )); then
  echo; echo "These secrets have no value yet. Fill each with: make secret APP=$APP ID=<secret-id>"
  printf '  - %s\n' "${missing[@]}"
  exit 1
fi

destroys=$(jq '[.resource_changes[] | select(.change.actions | index("delete"))] | length' plan.json)
echo
if [[ "$destroys" -gt 0 ]]; then
  echo "This plan DESTROYS $destroys resource(s), listed above."
  read -r -p "Type 'destroy $APP-$ENV' to continue: " answer
  [[ "$answer" == "destroy $APP-$ENV" ]] || die "not confirmed; nothing applied"
fi
read -r -p "Apply this plan to $PROJECT_ID ($APP-$ENV)? [y/N] " answer
[[ "$answer" == "y" || "$answer" == "Y" ]] || die "not confirmed; nothing applied"

terraform apply -input=false tfplan
rm -f tfplan
echo
terraform output
