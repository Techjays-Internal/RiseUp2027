#!/usr/bin/env bash
# Create a secret if needed and add a value typed at a hidden prompt.
# The value goes straight to Secret Manager: not into git, Terraform state or shell history.
source "$(dirname "$0")/lib.sh"
load_config
ID="${1:?usage: secret.sh <secret-id>}"

if ! gcloud secrets describe "$ID" --project "$PROJECT_ID" >/dev/null 2>&1; then
  gcloud secrets create "$ID" --project "$PROJECT_ID" --replication-policy=automatic --labels=managed-by=hand
fi
read -r -s -p "Value for $ID: " value; echo
[[ -n "$value" ]] || die "empty value"
printf '%s' "$value" | gcloud secrets versions add "$ID" --project "$PROJECT_ID" --data-file=-
