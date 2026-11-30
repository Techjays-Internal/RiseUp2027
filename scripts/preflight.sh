#!/usr/bin/env bash
# preflight: before ANY AWS operation, prove the credentials are your sandbox and nothing else.
#
#   scripts/preflight.sh <env|bootstrap>     check and print (masked) who you are
#   . scripts/preflight.sh; preflight <env>          as a library (deploy.sh, app.sh): exports TF_VAR_aws_account_id
#
# Refuses to continue when:
#   - AWS_PROFILE is unset or is "bos" (the BOS production profile, BOOTCAMP.md)
#   - SANDBOX_ACCOUNT_ID in .env is missing, not 12 digits, or a BOS production account (policies/guard.py list)
#   - the account the credentials belong to (aws sts get-caller-identity) is not SANDBOX_ACCOUNT_ID
#   - the CLI region is set to something other than the environment's region (terraform.tfvars)
# Terraform checks the account a second time on its own: provider allowed_account_ids = [var.aws_account_id].

_pf_repo() { cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd; }

_pf_python() {
  if [ -n "${PYTHON:-}" ]; then echo "$PYTHON"; return; fi
  python3 -c "" >/dev/null 2>&1 && echo python3 || echo python # python3 can be a Windows Store stub
}

mask_account() { local a=$1; echo "********${a: -4}"; }

preflight() {
  local env_name=${1:?usage: preflight <env|bootstrap>}
  local repo py tfvars expected_region identity account arn cli_region
  repo=$(_pf_repo)
  py=$(_pf_python)

  if [ -f "$repo/.env" ]; then set -a; . "$repo/.env"; set +a; fi

  if [ "$env_name" = bootstrap ]; then
    tfvars="$repo/bootstrap/terraform.tfvars"
  else
    # shellcheck source=envs.sh
    (. "$repo/scripts/envs.sh" && require_env "$env_name") || return 2
    tfvars="$repo/envs/$env_name/terraform.tfvars"
  fi

  # In CI the credentials come from OIDC environment variables, not a profile; every other check still applies.
  if [ -z "${AWS_PROFILE:-}" ] && [ "${CI:-}" != true ]; then
    echo "preflight: AWS_PROFILE is not set. Put AWS_PROFILE=devops-sandbox in .env (README: AWS setup)." >&2
    return 1
  fi
  if [ "${AWS_PROFILE:-}" = bos ] || [ "${AWS_DEFAULT_PROFILE:-}" = bos ]; then
    echo "preflight: refusing the 'bos' profile: that is the BOS production account (BOOTCAMP.md)." >&2
    return 1
  fi
  if ! [[ "${SANDBOX_ACCOUNT_ID:-}" =~ ^[0-9]{12}$ ]]; then
    echo "preflight: SANDBOX_ACCOUNT_ID in .env must be your sandbox's 12-digit account ID." >&2
    return 1
  fi
  "$py" "$repo/policies/guard.py" --check-value "$SANDBOX_ACCOUNT_ID" >&2 || return 1

  if ! identity=$(aws sts get-caller-identity --output text --query '[Account,Arn]' 2>&1); then
    echo "preflight: no working credentials for profile '${AWS_PROFILE:-<none>}':" >&2
    echo "  $identity" | head -3 >&2
    echo "  SSO: run 'aws sso login --profile ${AWS_PROFILE:-}'. IAM user: check 'aws configure list --profile ${AWS_PROFILE:-}'." >&2
    return 1
  fi
  account=$(echo "$identity" | awk '{print $1}')
  arn=$(echo "$identity" | awk '{print $2}')
  "$py" "$repo/policies/guard.py" --check-value "$account" >&2 || return 1
  if [ "$account" != "$SANDBOX_ACCOUNT_ID" ]; then
    echo "preflight: these credentials belong to account $(mask_account "$account"), not your sandbox $(mask_account "$SANDBOX_ACCOUNT_ID"). Stopping." >&2
    return 1
  fi

  expected_region=$(sed -n 's/^region *= *"\([a-z0-9-]*\)".*/\1/p' "$tfvars")
  cli_region=${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region 2>/dev/null || true)}}
  if [ -n "$cli_region" ] && [ "$cli_region" != "$expected_region" ]; then
    echo "preflight: the CLI region is $cli_region but $env_name is in $expected_region (env-from-ssm.py hard-codes us-east-1)." >&2
    return 1
  fi
  export AWS_REGION=$expected_region
  export TF_VAR_aws_account_id=$SANDBOX_ACCOUNT_ID

  echo "preflight ok: profile ${AWS_PROFILE:-<CI OIDC>}, account $(mask_account "$account") (= SANDBOX_ACCOUNT_ID), region $AWS_REGION"
  echo "              identity ${arn##*:} " | sed -E 's#(assumed-role/[^/]+/).*#\1<session>#'
}

# Run directly: check and exit.
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  set -uo pipefail
  preflight "${1:-dev}"
fi
