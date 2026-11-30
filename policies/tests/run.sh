#!/usr/bin/env bash
# Policy self-test: the BOS policies must FAIL the bad fixtures, and each expected rule must be the one that fires.
# Exit 0 when every bad change is caught. Output is the evidence (evidence/policy/).
set -uo pipefail

REPO=$(cd "$(dirname "$0")/../.." && pwd)
HERE="$REPO/policies/tests"
PYTHON=${PYTHON:-}
if [ -z "$PYTHON" ]; then python3 -c "" >/dev/null 2>&1 && PYTHON=python3 || PYTHON=python; fi  # python3 can be a Windows Store stub
if command -v checkov >/dev/null 2>&1; then CHECKOV=(checkov); else CHECKOV=("$PYTHON" -m checkov.main); fi
export PYTHONUTF8=1
OUT="$REPO/evidence/policy"
mkdir -p "$OUT"
fail=0

echo "== checkov with BOS policies on policies/tests/bad (expected: FAILED)"
"${CHECKOV[@]}" -d "$HERE/bad" --framework terraform --external-checks-dir "$REPO/policies/checkov" \
  --check CKV_BOS_1,CKV_BOS_2,CKV_BOS_3,CKV_BOS_4,CKV_BOS_6,CKV_AWS_3,CKV_AWS_16,CKV_AWS_17,CKV_AWS_53,CKV_AWS_54 --compact --quiet -o cli >"$OUT/bad-change-checkov.txt" 2>&1
rc=$?
cat "$OUT/bad-change-checkov.txt"
[ $rc -ne 0 ] || { echo "!! checkov passed the bad change"; fail=1; }

expect() { # expect <check id> <resource address>
  if grep -A1 "$1" "$OUT/bad-change-checkov.txt" | grep -q "FAILED for resource: $2"; then
    echo "caught: $1 on $2"
  else
    echo "!! NOT caught: $1 on $2"; fail=1
  fi
}
echo
expect CKV_BOS_2 aws_security_group_rule.ssh_debug
expect CKV_BOS_2 aws_vpc_security_group_ingress_rule.postgres
expect CKV_BOS_3 aws_iam_role_policy.read_all_parameters
expect CKV_BOS_4 aws_instance.scratch_host
expect CKV_BOS_6 aws_ebs_volume.extra_space
expect CKV_AWS_3 aws_ebs_volume.extra_space
expect CKV_AWS_17 aws_db_instance.quick_postgres
expect CKV_AWS_16 aws_db_instance.quick_postgres
expect CKV_AWS_53 aws_s3_bucket_public_access_block.dumps

echo
echo "== guard.py on a change that reuses production identifiers (expected: FAILED)"
"$PYTHON" "$REPO/policies/guard.py" "$HERE/bad/reuses-production.tf.txt" >"$OUT/bad-change-guard.txt" 2>&1
rc=$?
cat "$OUT/bad-change-guard.txt"
[ $rc -ne 0 ] || { echo "!! guard passed the bad change"; fail=1; }

echo
echo "== guard.py on a change with hard-coded credentials and an account ID (expected: FAILED)"
BAD_TMP=$(mktemp -d) # the fixture stores the keys split with %, so git never holds a key-shaped string
sed 's/%//g' "$HERE/bad/hardcoded-credentials.tf.txt" >"$BAD_TMP/hardcoded-credentials.tf.txt"
"$PYTHON" "$REPO/policies/guard.py" "$BAD_TMP/hardcoded-credentials.tf.txt" >"$OUT/bad-change-hardcoded.txt" 2>&1
rc=$?
rm -rf "$BAD_TMP"
cat "$OUT/bad-change-hardcoded.txt"
[ $rc -ne 0 ] || { echo "!! guard passed hard-coded credentials"; fail=1; }
for what in "access key ID" "secret access key" "account ID"; do
  grep -q "hardcoded-credentials.tf.txt:.*$what" "$OUT/bad-change-hardcoded.txt" && echo "caught: $what" || { echo "!! NOT caught: $what"; fail=1; }
done

echo
[ $fail = 0 ] && echo "policy self-test: every bad change was caught" || echo "policy self-test: FAILED"
exit $fail
