#!/usr/bin/env bash
# Pre-submission self-check: prints PASS/FAIL per item and exits non-zero if any item fails.
# Run with `make grade`. Read-only: no cloud calls, no changes to the working tree.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1
fails=0
log="$(mktemp)"
trap 'rm -f "$log"' EXIT
trap 'exit 130' INT TERM

check() { # check "<label>" <command...>
  local label="$1"; shift
  if "$@" >"$log" 2>&1; then
    printf 'PASS  %s\n' "$label"
  else
    printf 'FAIL  %s\n' "$label"; grep -v '^ok ' "$log" | sed 's/^/      /' | tail -25; fails=$((fails + 1))
  fi
}

fmt_clean() {
  local t=(modules)
  for d in deployments/*/terraform examples skills/terraform-modules/examples; do [ -d "$d" ] && t+=("$d"); done
  terraform fmt -check -recursive "${t[@]}"
}

checkov_modules() {
  local s
  s="$(python3 -I scripts/risk-skips.py --checkov "${ENVIRONMENT:-dev}" infra-pilot.yaml infra-pilot.aws.yaml)"
  checkov -d modules --framework terraform --quiet --compact --external-checks-dir policies/checkov \
    --skip-path '\.terraform' --baseline policies/checkov-modules.baseline ${s:+--skip-check "$s"}
}

skills_present() {
  [ -d skills ] || { echo "skills/ missing"; return 1; }
  local n; n=$(find skills -name SKILL.md | wc -l | tr -d ' ')
  echo "$n SKILL.md file(s)"; [ "$n" -gt 0 ]
}

plan_reviews_present() {
  local n; n=$(find docs/plan-reviews -name '*.md' 2>/dev/null | wc -l | tr -d ' ')
  echo "$n review(s)"; [ "$n" -gt 0 ]
}

no_account_ids() {
  # Committable .tf/.hcl files (tracked, or untracked and not ignored). 000000000000 is the emulator;
  # 763104351884 is AWS's public Deep Learning Containers registry (AWS-owned, not ours; llmops/infra/sagemaker.tf).
  local files
  if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    files=$(git ls-files --cached --others --exclude-standard -- '*.tf' '*.hcl')
  else
    files=$(find . \( -name '*.tf' -o -name '*.hcl' \) -not -path '*/.terraform/*')
  fi
  local hits
  hits=$(printf '%s\n' "$files" | tr '\n' '\0' | xargs -0 grep -nE '(^|[^0-9A-Za-z])[0-9]{12}([^0-9A-Za-z]|$)' 2>/dev/null \
    | grep -vE '000000000000|763104351884' | sed -E 's/[0-9]{12}/<account-id>/g')
  [ -z "$hits" ] || { echo "$hits"; return 1; }
}

workflow_present() {
  if [ -f .github/workflows/terraform.yml ]; then return 0; fi
  if [ -f ci/workflows/terraform.yml ]; then
    echo "submission snapshot: .github/workflows removed by the submit tool; ci/workflows is the copy"
    return 0
  fi
  return 1
}

echo "infra-pilot pre-submission check"
check "terraform fmt clean (modules, deployment roots)"       fmt_clean
check "every module and root passes init + validate"          scripts/ci-validate.sh
check "conftest verify (Rego policy unit tests)"              conftest verify --no-color --policy policies/terraform
check "checkov passes on modules (custom checks, register)"   checkov_modules
check "skills/ exists with SKILL.md files"                    skills_present
check "docs/plan-reviews/ has at least one review"            plan_reviews_present
check "no 12-digit AWS account ID in committable .tf/.hcl"    no_account_ids
# The submit tool cannot push .github/workflows, so a submission snapshot carries only the identical
# copy in ci/workflows (scripts/ci-validate.sh checks the two match whenever both exist).
check "CI workflow exists (.github/workflows or ci/workflows)" workflow_present
check "docs/iam/ exists"                                      test -d docs/iam

echo
if [ "$fails" -eq 0 ]; then echo "RESULT: PASS (all checks)"; else echo "RESULT: FAIL ($fails check(s) failed)"; fi
exit $(( fails > 0 ))
