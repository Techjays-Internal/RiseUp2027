#!/usr/bin/env bash
# Policy checks, run the same way as the pipeline gates (internal/gates/gates.go):
#   1. conftest verify    : Rego unit tests (policies/terraform/*_test.rego)
#   2. conftest test      : the committed blocked-plan example must fail, its baseline must pass
#   3. checkov            : custom checks (policies/checkov) on modules, deployment roots and the Week 2
#                           LLMOps root (llmops/infra), and on
#                           the committed baseline plan with the pipeline's exact flags
#   4. tflint             : policies/tflint/aws.hcl on every AWS deployment root and on llmops/infra
# Findings accepted for $ENVIRONMENT (default dev) in the risk register (infra-pilot.yaml and
# infra-pilot.aws.yaml) are passed to Checkov as --skip-check, as the pipeline accepts them.
# Exits non-zero if any check fails. Used by CI (.github/workflows/terraform.yml) and `make ci-policy`.
#
# Optional: limit the Terraform scans to some directories, given as arguments or in CI_TF_DIRS
# (whitespace-separated, repository-relative; scripts/tf-changed-dirs.sh prints them). Then Checkov and
# TFLint run only on the listed deployment roots and llmops/infra, and the module scan (one scan of
# modules/ against its baseline file) runs only when a listed directory is under modules/. The Conftest
# checks and the baseline-plan Checkov run always (they test the policies, not a root). Without a list
# every check runs exactly as before.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1
vdir=""   # tflint var-file directory: removed on exit or interrupt as well as after each root
trap 'rm -rf "${vdir:-}"' EXIT
trap 'exit 130' INT TERM
ENVIRONMENT="${ENVIRONMENT:-dev}"
EXAMPLE=docs/examples/blocked-plan
fail=0

only=()
if [ "$#" -gt 0 ]; then
  only=("$@")
elif [ -n "${CI_TF_DIRS:-}" ]; then
  while IFS= read -r d; do [ -n "$d" ] && only+=("$d"); done < <(tr -s ' \t' '\n\n' <<<"$CI_TF_DIRS")
fi
scan_modules=1
scan_roots=()   # deployment roots and llmops/infra to scan with Checkov and TFLint
if [ "${#only[@]}" -gt 0 ]; then
  scan_modules=0
  for d in "${only[@]}"; do
    d="${d%/}"
    case "$d" in /*|..|../*|*/..|*/../*) echo "FAIL     $d: give repository-relative directories"; exit 2 ;; esac
    [ -d "$d" ] || { echo "FAIL     $d: no such directory"; exit 2; }
    case "$d" in
      modules/*) scan_modules=1 ;;
      deployments/*/terraform|llmops/infra) scan_roots+=("$d") ;;
      *) ;;   # examples/*: validated by ci-validate.sh; not scanned here today either
    esac
  done
  echo "==> limited to the given directories: modules scan $([ "$scan_modules" -eq 1 ] && echo on || echo off), ${#scan_roots[@]} root(s)"
else
  for d in deployments/*/terraform llmops/infra; do [ -d "$d" ] && scan_roots+=("$d"); done
fi

ok()  { echo "ok       $*"; }
bad() { echo "FAIL     $*"; fail=1; }

echo "==> conftest verify (policy unit tests)"
if out=$(conftest verify --no-color --policy policies/terraform 2>&1); then ok "$(echo "$out" | tail -1)"; else echo "$out"; bad "conftest verify"; fi

echo "==> conftest test on the committed example plans"
ct() { conftest test --no-color --policy policies/terraform --data "$EXAMPLE/spec-data.json" --namespace infrapilot "$1"; }
if [ -f "$EXAMPLE/plan.json" ]; then
  if out=$(ct "$EXAMPLE/baseline-plan.json" 2>&1); then ok "baseline plan passes"; else echo "$out"; bad "baseline plan should pass"; fi
  out=$(ct "$EXAMPLE/plan.json" 2>&1)
  if [ $? -ne 0 ] && grep -q 'IP-002' <<<"$out" && grep -q 'IP-003' <<<"$out"; then
    ok "blocked plan is blocked (IP-002, IP-003)"
  else
    echo "$out"; bad "blocked plan should fail with IP-002 and IP-003"
  fi
else
  bad "$EXAMPLE/plan.json missing"
fi
# Real AWS plan (8 Dec 2026): a wildcard Bedrock grant must be blocked by IP-015 and IP-016.
AWSEX="$EXAMPLE/aws-bedrock-wildcard"
cta() { conftest test --no-color --policy policies/terraform --data "$AWSEX/spec-data.json" --namespace infrapilot "$1"; }
if [ -f "$AWSEX/plan.json" ]; then
  if out=$(cta "$AWSEX/baseline-plan.json" 2>&1); then ok "AWS baseline plan passes"; else echo "$out"; bad "AWS baseline plan should pass"; fi
  out=$(cta "$AWSEX/plan.json" 2>&1)
  if [ $? -ne 0 ] && grep -q 'IP-015' <<<"$out" && grep -q 'IP-016' <<<"$out"; then
    ok "AWS wildcard-Bedrock plan is blocked (IP-015, IP-016)"
  else
    echo "$out"; bad "AWS wildcard-Bedrock plan should fail with IP-015 and IP-016"
  fi
else
  bad "$AWSEX/plan.json missing"
fi

SKIPS="$(python3 -I scripts/risk-skips.py --checkov "$ENVIRONMENT" infra-pilot.yaml infra-pilot.aws.yaml)"
echo "==> checkov (custom checks + risk register skips for $ENVIRONMENT: ${SKIPS:-none})"
ck=(checkov --quiet --compact --external-checks-dir policies/checkov --skip-path '\.terraform')
[ -n "$SKIPS" ] && ck+=(--skip-check "$SKIPS")
# Modules: static HCL scan. policies/checkov-modules.baseline lists the known findings that a static
# scan cannot resolve (dynamic blocks, variables); any NEW finding fails. The pipeline re-checks
# every module on the resolved plan, where the baseline does not apply.
if [ "$scan_modules" -eq 0 ]; then
  echo "skip     checkov modules (no listed directory under modules/)"
elif "${ck[@]}" -d modules --framework terraform --baseline policies/checkov-modules.baseline; then ok "checkov modules"; else bad "checkov modules"; fi
for d in ${scan_roots[@]+"${scan_roots[@]}"}; do
  # App-scoped register entries apply only to their own deployment (llmops/infra gets none).
  app=""; case "$d" in deployments/*) app="$(basename "$(dirname "$d")")";; esac
  rs="$(python3 -I scripts/risk-skips.py --checkov ${app:+--app "$app"} "$ENVIRONMENT" infra-pilot.yaml infra-pilot.aws.yaml)"
  ckd=(checkov --quiet --compact --external-checks-dir policies/checkov --skip-path '\.terraform')
  [ -n "$rs" ] && ckd+=(--skip-check "$rs")
  if "${ckd[@]}" -d "$d" --framework terraform; then ok "checkov $d"; else bad "checkov $d"; fi
done
# The pipeline's exact invocation (terraform_plan framework) on the committed baseline plan.
# The baseline example is the generated example-voting-app root, so its app-scoped entries apply.
PLAN_SKIPS="$(python3 -I scripts/risk-skips.py --checkov --app example-voting-app "$ENVIRONMENT" infra-pilot.aws.yaml)"
if checkov --quiet --compact -f "$EXAMPLE/baseline-plan.json" --framework terraform_plan \
     --external-checks-dir policies/checkov ${PLAN_SKIPS:+--skip-check "$PLAN_SKIPS"}; then
  ok "checkov baseline plan (terraform_plan)"
else
  bad "checkov baseline plan (terraform_plan)"
fi

echo "==> tflint (policies/tflint/aws.hcl, as the pipeline)"
if command -v tflint >/dev/null; then
  cfg="$ROOT/policies/tflint/aws.hcl"
  if tflint --init --config "$cfg" >/dev/null; then
    for d in ${scan_roots[@]+"${scan_roots[@]}"}; do
      grep -q 'hashicorp/aws' "$d"/*.tf 2>/dev/null || continue
      # The pipeline passes the built image map; CI uses placeholders for the keys main.tf reads.
      vdir="$(mktemp -d)"; vf="$vdir/ci.tfvars.json"
      python3 -I - "$d" >"$vf" <<'EOF'
import glob, json, re, sys
keys, pkgs = set(), set()
for f in glob.glob(sys.argv[1] + "/*.tf"):
    src = open(f).read()
    keys |= set(re.findall(r'var\.images\["([^"]+)"\]', src))
    pkgs |= set(re.findall(r'var\.function_packages\["([^"]+)"\]', src))
out = {"images": {k: "registry.example/ci/" + k + ":ci" for k in sorted(keys)}}
if pkgs:  # function roots: the pipeline passes built package paths; CI uses an empty placeholder zip
    import os, tempfile, zipfile
    z = os.path.join(tempfile.mkdtemp(), "placeholder.zip")
    with zipfile.ZipFile(z, "w") as fh:
        fh.writestr("placeholder.txt", "ci")
    out["function_packages"] = {k: z for k in sorted(pkgs)}
print(json.dumps(out))
EOF
      if (cd "$d" && tflint --config "$cfg" --call-module-type=all --var-file "$vf" --minimum-failure-severity=error); then
        ok "tflint $d"
      else
        bad "tflint $d"
      fi
      rm -rf "$vdir"
    done
  else
    bad "tflint --init"
  fi
else
  bad "tflint not installed"
fi

[ "$fail" -eq 0 ] && echo "==> all policy checks passed" || echo "==> policy checks FAILED"
exit "$fail"
