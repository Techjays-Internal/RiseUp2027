#!/usr/bin/env bash
# Security scan of the infra-pilot repository (`make security`).
#
#   govulncheck  Go dependency and standard-library vulnerabilities reachable from the code
#   gosec        Go code security (exec, file permissions, path traversal, crypto, unhandled errors)
#   staticcheck  Go static analysis (SA checks count as low; style checks are informational)
#   go vet       Go correctness checks
#   trivy        dependencies, secrets and IaC misconfiguration (deliberately insecure fixtures skipped)
#   gitleaks     secrets, with the repository's .gitleaks.toml
#   checkov      Terraform modules (custom checks, policies/checkov-modules.baseline) and GitHub workflows
#   ci checks    actions pinned to commit SHAs, permissions, triggers, verified downloads
#
# Raw outputs go to a temporary directory (or $1); scripts/security-summary.py prints the counts and
# the score and exits 1 when a high or critical finding is neither fixed nor accepted
# (policies/security-accepted.json, the Checkov baseline, docs/security/manual-findings.json).
# SAVE=docs/security/results/<date> also stores the summary there. A scanner that is missing or
# fails to run also fails the scan. Needs no cloud access; trivy and govulncheck fetch their
# vulnerability databases.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1
RAW="${1:-$(mktemp -d)}"
mkdir -p "$RAW"
GOBIN="$(go env GOPATH)/bin"
export PATH="$PATH:$GOBIN"
fail=0
need() { command -v "$1" >/dev/null || { echo "MISSING  $1 ($2)"; fail=1; return 1; }; }
step() { echo "==> $*"; }

step "govulncheck"
if need govulncheck "go install golang.org/x/vuln/cmd/govulncheck@latest"; then
  govulncheck -format json ./... >"$RAW/govulncheck.json" 2>"$RAW/govulncheck.err" || { echo "govulncheck failed: $(tail -3 "$RAW/govulncheck.err")"; fail=1; }
fi

step "gosec"
if need gosec "go install github.com/securego/gosec/v2/cmd/gosec@latest"; then
  # exit 1 only means findings; a missing report means it did not run. No -quiet: with it, gosec
  # writes no report at all when there are no findings.
  gosec -fmt json -out "$RAW/gosec.json" -exclude-dir=.infra-pilot -exclude-dir=bin ./... >/dev/null 2>"$RAW/gosec.err"
  [ -s "$RAW/gosec.json" ] || { echo "gosec failed: $(tail -3 "$RAW/gosec.err")"; fail=1; }
fi

step "staticcheck"
if need staticcheck "go install honnef.co/go/tools/cmd/staticcheck@latest"; then
  staticcheck -f json ./... >"$RAW/staticcheck.json" 2>"$RAW/staticcheck.err"
fi

step "go vet"
go vet ./... >"$RAW/govet.txt" 2>&1 || true

step "trivy (vuln, secret, misconfig)"
# internal/scan/testdata holds repository-scanner fixtures (e.g. a Django requirements file); they are
# parsed by tests, never installed or deployed, so their pinned versions are not dependencies.
if need trivy "brew install trivy"; then
  trivy fs --quiet --skip-version-check --scanners vuln,secret,misconfig \
    --skip-dirs .infra-pilot --skip-dirs evals/.work --skip-dirs testdata/scanner-benchmark/insecure \
    --skip-dirs internal/scan/testdata \
    --skip-dirs bin --skip-dirs docs/examples --skip-dirs '**/.terraform' \
    --format json --output "$RAW/trivy.json" . 2>"$RAW/trivy.err" || { echo "trivy failed: $(tail -3 "$RAW/trivy.err")"; fail=1; }
fi

step "gitleaks"
if need gitleaks "brew install gitleaks"; then
  gitleaks detect --no-git --source . -c .gitleaks.toml --no-banner --exit-code 0 -f json -r "$RAW/gitleaks.json" >/dev/null 2>"$RAW/gitleaks.err" \
    || { echo "gitleaks failed: $(tail -3 "$RAW/gitleaks.err")"; fail=1; }
fi

step "checkov (modules, GitHub workflows)"
if need checkov "pip install checkov"; then
  # Without --baseline: the summary marks baseline entries as accepted and counts them.
  checkov --quiet --compact --external-checks-dir policies/checkov --skip-path '\.terraform' \
    -d modules --framework terraform -o json >"$RAW/checkov-modules.json" 2>"$RAW/checkov.err"
  [ -s "$RAW/checkov-modules.json" ] || { echo "checkov failed: $(tail -3 "$RAW/checkov.err")"; fail=1; }
  checkov --quiet --compact -d .github --framework github_actions -o json >"$RAW/checkov-gha.json" 2>>"$RAW/checkov.err"
fi

step "summary"
args=("$RAW" --root "$ROOT" --label "${LABEL:-current}")
[ -n "${SAVE:-}" ] && args+=(--out "$SAVE")
python3 -I scripts/security-summary.py "${args[@]}"
rc=$?
echo "raw outputs: $RAW"
if [ "$fail" -ne 0 ]; then echo "==> security scan FAILED: a scanner is missing or did not run"; exit 2; fi
if [ "$rc" -ne 0 ]; then echo "==> security scan FAILED: new high/critical findings (see above)"; exit 1; fi
echo "==> security scan passed: no open high/critical findings"
