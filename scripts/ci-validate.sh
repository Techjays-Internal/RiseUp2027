#!/usr/bin/env bash
# terraform fmt -check, then init -backend=false + validate on every Terraform root:
# each module, each module example, each generated deployment root, and the Week 2 LLMOps root
# (llmops/infra).
# Exits non-zero if any step fails. Used by CI (.github/workflows/terraform.yml) and `make ci-validate`.
#
# Roots are initialised one at a time with a shared provider cache that is created first.
# Terraform reports an error when TF_PLUGIN_CACHE_DIR points to a missing directory (the Makefile
# exports one but never created it), and its plugin cache is not safe for concurrent writers.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# Outside CI, validate a clean copy (like a fresh checkout) so local .terraform/ directories
# are neither used nor changed. A stale .terraform/modules/modules.json makes Terraform 1.17.2
# hang in init ("Module installer: begin <module>"), and init would otherwise write lock files
# and provider links into the working tree. Set CI_VALIDATE_IN_PLACE=1 to skip the copy.
if [ -z "${CI:-}" ] && [ -z "${CI_VALIDATE_IN_PLACE:-}" ]; then
  WORK="$(mktemp -d)"
  trap 'rm -rf "$WORK"' EXIT
  rsync -a --exclude .terraform --exclude '*.tfstate*' --exclude '*.tfplan' \
    --include '/modules/***' --include '/deployments/' --include '/deployments/*/' \
    --include '/deployments/*/terraform/***' --include '/examples/***' \
    --include '/llmops/' --include '/llmops/infra/***' --exclude '*' ./ "$WORK/"
  echo "==> validating a clean copy in $WORK"
  cd "$WORK"
fi

TF="${TF:-terraform}"
export TF_IN_AUTOMATION=1
export TF_INPUT=0
export TF_PLUGIN_CACHE_DIR="${TF_PLUGIN_CACHE_DIR:-$HOME/.cache/infra-pilot/terraform-plugins}"
# Let roots without a committed lock file link providers from the cache instead of downloading
# them again (validation only; committed lock files are still verified).
export TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE=1
mkdir -p "$TF_PLUGIN_CACHE_DIR"

fail=0

# CI runs fmt as its own job and sets SKIP_FMT=1 here.
if [ -z "${SKIP_FMT:-}" ]; then
  echo "==> terraform fmt -check"
  fmt_targets=(modules)
  for d in deployments/*/terraform examples llmops/infra; do [ -d "$d" ] && fmt_targets+=("$d"); done
  if "$TF" fmt -check -recursive -diff "${fmt_targets[@]}"; then
    echo "ok       fmt"
  else
    echo "FAIL     fmt (run: terraform fmt -recursive ${fmt_targets[*]})"
    fail=1
  fi
fi

# Every directory holding .tf files directly, except tests and downloaded code.
roots=()
while IFS= read -r d; do roots+=("$d"); done < <(
  { find modules -name '*.tf' -not -path '*/.terraform/*' -not -path '*/tests/*' -exec dirname {} \; ;
    for d in deployments/*/terraform examples/* llmops/infra; do ls "$d"/*.tf >/dev/null 2>&1 && echo "$d"; done; } | sort -u
)

echo "==> terraform init -backend=false + validate (${#roots[@]} roots)"
log="$(mktemp)"
for d in "${roots[@]}"; do
  rm -f "$d/.terraform/modules/modules.json"   # Terraform 1.17.2 init hang guard (in-place runs)
  if ! (cd "$d" && "$TF" init -backend=false -input=false -no-color >"$log" 2>&1); then
    echo "FAIL     $d (init)"; sed 's/^/         /' "$log" | tail -20; fail=1; continue
  fi
  if (cd "$d" && "$TF" validate -no-color >"$log" 2>&1); then
    echo "ok       $d"
  else
    echo "FAIL     $d (validate)"; sed 's/^/         /' "$log" | tail -20; fail=1
  fi
done

[ "$fail" -eq 0 ] && echo "==> all roots valid" || echo "==> validation FAILED"
rm -f "$log"
exit "$fail"
