#!/usr/bin/env bash
# Workflow mirror check (GIT-04), then terraform fmt -check and init -backend=false + validate on every
# Terraform root:
# each module, each module example, each generated deployment root, the terraform-modules skill's
# worked examples (skills/terraform-modules/examples/*), and the Week 2 LLMOps root (llmops/infra).
# Exits non-zero if any step fails. Used by CI (.github/workflows/terraform.yml) and `make ci-validate`.
#
# Optional: limit fmt and validate to some Terraform directories, given as arguments or in CI_TF_DIRS
# (whitespace-separated, repository-relative; scripts/tf-changed-dirs.sh prints the changed ones plus
# the roots that source them). Without a list every root is checked, exactly as before. The workflow
# mirror check always runs first.
#
# Roots are initialised one at a time with a shared provider cache that is created first.
# Terraform reports an error when TF_PLUGIN_CACHE_DIR points to a missing directory (the Makefile
# exports one but never created it), and its plugin cache is not safe for concurrent writers.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1
# One cleanup for every temp path; Ctrl+C or a kill exits through it too.
WORK="" log=""
trap 'rm -rf "${WORK:-}"; rm -f "${log:-}"' EXIT
trap 'exit 130' INT TERM

fail=0

# Optional directory list (see the header). Checked here, before the working directory changes.
only=()
if [ "$#" -gt 0 ]; then
  only=("$@")
elif [ -n "${CI_TF_DIRS:-}" ]; then
  while IFS= read -r d; do [ -n "$d" ] && only+=("$d"); done < <(tr -s ' \t' '\n\n' <<<"$CI_TF_DIRS")
fi
if [ "${#only[@]}" -gt 0 ]; then
  for i in "${!only[@]}"; do
    d="${only[$i]%/}"; only[$i]="$d"
    case "$d" in /*|..|../*|*/..|*/../*) echo "FAIL     $d: give repository-relative directories"; exit 2 ;; esac
    if ! ls "$d"/*.tf >/dev/null 2>&1; then echo "FAIL     $d: no .tf files there"; exit 2; fi
  done
fi

# GIT-04: ci/workflows/ is a byte-identical mirror of .github/workflows/ (the submit tool uploads the
# mirror). Checked before the clean copy below, which leaves both directories out.
echo "==> workflow mirror (.github/workflows = ci/workflows)"
if [ ! -d .github/workflows ] && [ -f ci/workflows/terraform.yml ]; then
  echo "ok       workflow mirror (submission snapshot: .github/workflows removed by the submit tool;"
  echo "         ci/workflows is the copy)"
elif mirror_diff="$(diff -r .github/workflows ci/workflows 2>&1)"; then
  echo "ok       workflow mirror"
else
  echo "$mirror_diff" | sed 's/^/         /' | head -40
  echo "FAIL     .github/workflows and ci/workflows differ: edit .github/workflows, then run"
  echo "         rm -rf ci/workflows && cp -R .github/workflows ci/workflows"
  fail=1
fi

# Outside CI, validate a clean copy (like a fresh checkout) so local .terraform/ directories
# are neither used nor changed. A stale .terraform/modules/modules.json makes Terraform 1.17.2
# hang in init ("Module installer: begin <module>"), and init would otherwise write lock files
# and provider links into the working tree. Set CI_VALIDATE_IN_PLACE=1 to skip the copy.
if [ -z "${CI:-}" ] && [ -z "${CI_VALIDATE_IN_PLACE:-}" ]; then
  WORK="$(mktemp -d)"
  rsync -a --exclude .terraform --exclude '*.tfstate*' --exclude '*.tfplan' \
    --include '/modules/***' --include '/deployments/' --include '/deployments/*/' \
    --include '/deployments/*/terraform/***' --include '/examples/***' \
    --include '/llmops/' --include '/llmops/infra/***' \
    --include '/skills/' --include '/skills/terraform-modules/' --include '/skills/terraform-modules/examples/***' \
    --exclude '*' ./ "$WORK/"
  echo "==> validating a clean copy in $WORK"
  cd "$WORK" || exit 1
fi

TF="${TF:-terraform}"
export TF_IN_AUTOMATION=1
export TF_INPUT=0
export TF_PLUGIN_CACHE_DIR="${TF_PLUGIN_CACHE_DIR:-$HOME/.cache/infra-pilot/terraform-plugins}"
# Locally, let roots without a committed lock file link providers from the cache instead of
# downloading them again (validation only; committed lock files are still verified). Not in CI:
# there a cached provider must match the lock files (SEC-21), so lock-less roots download.
[ -n "${CI:-}" ] || export TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE=1
mkdir -p "$TF_PLUGIN_CACHE_DIR"

# CI runs fmt as its own job and sets SKIP_FMT=1 here.
if [ -z "${SKIP_FMT:-}" ]; then
  echo "==> terraform fmt -check"
  if [ "${#only[@]}" -gt 0 ]; then
    fmt_targets=("${only[@]}")
  else
    fmt_targets=(modules)
    for d in deployments/*/terraform examples llmops/infra skills/terraform-modules/examples; do [ -d "$d" ] && fmt_targets+=("$d"); done
  fi
  if "$TF" fmt -check -recursive -diff "${fmt_targets[@]}"; then
    echo "ok       fmt"
  else
    echo "FAIL     fmt (run: terraform fmt -recursive ${fmt_targets[*]})"
    fail=1
  fi
fi

# Every directory holding .tf files directly, except tests and downloaded code.
# With a directory list, only those.
roots=()
if [ "${#only[@]}" -gt 0 ]; then
  roots=("${only[@]}")
else
  while IFS= read -r d; do roots+=("$d"); done < <(
  { find modules -name '*.tf' -not -path '*/.terraform/*' -not -path '*/tests/*' -exec dirname {} \; ;
    for d in deployments/*/terraform examples/* llmops/infra skills/terraform-modules/examples/*; do ls "$d"/*.tf >/dev/null 2>&1 && echo "$d"; done; } | sort -u
  )
fi

echo "==> terraform init -backend=false + validate (${#roots[@]} roots${only[0]:+, from the given list})"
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
