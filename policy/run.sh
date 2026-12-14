#!/usr/bin/env bash
# The policy gate: checkov's built-in checks plus our own (policy/checkov/), on every
# Terraform root. Offline: needs no cloud credentials.
#
#   policy/run.sh                 gate every root; exit 1 on any failed check
#   policy/run.sh --self-test     prove our rules catch policy/tests/bad-change
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CHECKOV="${CHECKOV:-$ROOT/tools/.venv/bin/checkov}"
command -v "$CHECKOV" >/dev/null || CHECKOV=checkov
EXT="$ROOT/policy/checkov"
OUT="$ROOT/policy/evidence"
mkdir -p "$OUT"

run() {  # run <dir> <report-name>
  "$CHECKOV" -d "$1" --framework terraform --external-checks-dir "$EXT" \
    --download-external-modules false --skip-download --compact --quiet \
    -o cli -o junitxml --output-file-path "console,$OUT/$2.junit.xml"
}

if [[ "${1:-}" == "--self-test" ]]; then
  echo "== self-test: our rules must fail the bad change"
  set +e
  out=$("$CHECKOV" -d "$ROOT/policy/tests/bad-change" --framework terraform --external-checks-dir "$EXT" \
          --check RISEUP_AWS_1,RISEUP_AWS_2,RISEUP_AWS_3 --skip-download --compact --quiet -o cli 2>&1)
  set -e
  echo "$out" > "$OUT/self-test-bad-change.txt"
  echo "$out"
  for id in RISEUP_AWS_1 RISEUP_AWS_2 RISEUP_AWS_3; do
    grep -q "$id" <<<"$out" || { echo "SELF-TEST FAILED: $id did not catch the bad change"; exit 1; }
  done
  echo "self-test passed: every custom rule caught its mistake"
  exit 0
fi

status=0
for d in envs/bos/dev envs/bos/staging envs/bos/staging-model bootstrap-aws; do
  [[ -d "$ROOT/$d" ]] || continue
  echo "== $d"
  run "$ROOT/$d" "$(echo "$d" | tr / -)" || status=1
done
exit $status
