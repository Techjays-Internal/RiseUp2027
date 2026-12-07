#!/usr/bin/env bash
# Push GEMINI_API_KEY and HF_TOKEN from the local .env (git-ignored) to SSM SecureString under
# /bos-llm/. Values are never printed and never enter Terraform state.
source "$(dirname "$0")/lib.sh"
[ -f .env ] || die "copy .env.example to .env and fill it"
while IFS='=' read -r k v; do
  [[ "$k" =~ ^(GEMINI_API_KEY|HF_TOKEN)$ ]] || continue
  [ -n "$v" ] || { echo "skip $k (empty)"; continue; }
  aws ssm put-parameter --name "/$NAME/$k" --type SecureString --value "$v" --overwrite >/dev/null
  echo "stored /$NAME/$k"
done < <(grep -v '^\s*#' .env | tr -d '\r')
