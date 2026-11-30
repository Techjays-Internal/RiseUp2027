#!/usr/bin/env bash
# bootstrap: the one-time state bucket (and, with TF_VAR_github_repository, the GitHub OIDC roles) in your sandbox.
#
#   scripts/bootstrap.sh plan     preflight -> plan -> review (make bootstrap-plan)
#   scripts/bootstrap.sh apply    YOU approve -> apply that plan (make bootstrap-apply)
#   scripts/bootstrap.sh output   the bucket name for envs/<env>/backend.hcl (make bootstrap-output)
#
# Its own state is local (bootstrap/terraform.tfstate, gitignored) because it creates the bucket the others use.
# The bucket and its key have prevent_destroy: nothing here removes them.
set -euo pipefail

ACTION=${1:?usage: bootstrap.sh plan|apply|output}
REPO=$(cd "$(dirname "$0")/.." && pwd)
DIR="$REPO/bootstrap"
PLAN="$DIR/bootstrap.tfplan"
# shellcheck source=preflight.sh
. "$REPO/scripts/preflight.sh"
preflight bootstrap

tf() { terraform -chdir="$DIR" "$@"; }

case "$ACTION" in
  plan)
    tf init -input=false >/dev/null
    tf plan -input=false -out="$PLAN"
    echo "read the plan above, then: make bootstrap-apply"
    ;;
  apply)
    [ -f "$PLAN" ] || { echo "no bootstrap plan: run make bootstrap-plan and read it first" >&2; exit 1; }
    read -r -p "Apply the bootstrap plan in your sandbox? Type 'bootstrap' to approve: " answer || answer=""
    [ "$answer" = bootstrap ] || { echo "not approved: nothing applied"; exit 1; }
    tf apply -input=false "$PLAN"
    rm -f -- "$PLAN"
    echo "next: put the state_bucket output into envs/dev/backend.hcl and envs/staging/backend.hcl"
    ;;
  output)
    tf output
    ;;
  *) echo "usage: bootstrap.sh plan|apply|output" >&2; exit 2 ;;
esac
