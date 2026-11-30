#!/usr/bin/env bash
# check: everything that runs from a fresh clone with NO cloud credentials. Same steps as .github/workflows/ci.yml.
#
#   scripts/check.sh            all checks (make validate)
#   scripts/check.sh quick      fmt, guard, static checkov, policy self-test (no terraform init)
#
# Needs terraform >= 1.11, python3 and checkov (pip install checkov). Internet for the provider download on first run.
# Writes its output to evidence/checks/.
set -uo pipefail

REPO=$(cd "$(dirname "$0")/.." && pwd)
OUT="$REPO/evidence/checks"
PYTHON=${PYTHON:-}
if [ -z "$PYTHON" ]; then python3 -c "" >/dev/null 2>&1 && PYTHON=python3 || PYTHON=python; fi  # python3 can be a Windows Store stub
if command -v checkov >/dev/null 2>&1; then CHECKOV=(checkov); else CHECKOV=("$PYTHON" -m checkov.main); fi
export PYTHONUTF8=1
mkdir -p "$OUT"
cd "$REPO"
FAILED=()

step() { # step <name> <command...>: run, keep the output, remember failures
  local name=$1; shift
  printf '%-34s' "$name"
  if "$@" >"$OUT/$name.txt" 2>&1; then echo "ok"; else echo "FAILED (evidence/checks/$name.txt)"; FAILED+=("$name"); fi
}

step 01-terraform-fmt terraform fmt -check -recursive -diff modules envs bootstrap
step 02-guard-identifiers-credentials "$PYTHON" policies/guard.py
# The real roots only: policies/tests/bad must fail, and step 04 checks that it does.
step 03-checkov-static "${CHECKOV[@]}" -d modules -d envs -d bootstrap --framework terraform \
  --external-checks-dir policies/checkov --skip-path '\.terraform' --compact --quiet
step 04-policy-selftest bash policies/tests/run.sh

if [ "${1:-}" != quick ]; then
  export TF_PLUGIN_CACHE_DIR=${TF_PLUGIN_CACHE_DIR:-$HOME/.terraform.d/plugin-cache}
  mkdir -p "$TF_PLUGIN_CACHE_DIR"
  validate() { # one persistent data dir per root keeps repeat runs fast (shared with offline-plan.sh)
    local dir=$1 data="$HOME/.cache/bos-infra/tfdata-$(basename "$1")"
    mkdir -p "$data"
    TF_DATA_DIR="$data" terraform -chdir="$dir" init -backend=false -input=false -no-color >/dev/null &&
      TF_DATA_DIR="$data" terraform -chdir="$dir" validate -no-color
  }
  tftest() { # all module tests share one data dir: same providers, run one after another
    local dir=$1 data="$HOME/.cache/bos-infra/tfdata-modules"
    mkdir -p "$data"
    TF_DATA_DIR="$data" terraform -chdir="$dir" init -backend=false -input=false -no-color >/dev/null &&
      TF_DATA_DIR="$data" terraform -chdir="$dir" test -no-color
  }
  for root in bootstrap envs/*/; do
    root=${root%/}
    step "05-validate-$(basename "$root")" validate "$root"
  done
  for mod in modules/*/; do
    mod=${mod%/}
    [ -d "$mod/tests" ] && step "06-test-$(basename "$mod")" tftest "$mod"
  done
  for env in envs/*/; do
    env=$(basename "$env")
    step "07-offline-plan-$env" bash scripts/offline-plan.sh "$env"
  done
fi

echo
if [ ${#FAILED[@]} -eq 0 ]; then echo "all checks passed"; else echo "failed: ${FAILED[*]}"; exit 1; fi
