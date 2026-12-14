#!/usr/bin/env bash
# Offline tests of scripts/week3-final-runs.sh and scripts/collect-final-runs-evidence.sh.
# No cloud, no model, no network: synthetic run records and a stub `aws` on PATH.
#   scripts/tests/test-final-runs.sh        (also: make final-runs-test)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUNNER="$ROOT/scripts/week3-final-runs.sh"
COLLECT="$ROOT/scripts/collect-final-runs-evidence.sh"
T="$(mktemp -d)/with space"; mkdir -p "$T"  # 14 Dec: the owner checkout path has spaces; every path helper must survive them
trap '[ -n "${KEEP:-}" ] || rm -rf "$T"' EXIT
pass=0; failn=0
ok()  { pass=$((pass + 1)); printf '  ok    %s\n' "$1"; }
bad() { failn=$((failn + 1)); printf '  FAIL  %s\n' "$1"; [ -z "${2:-}" ] || sed 's/^/        /' "$2" | head -20; }
expect_rc() { # name, want (0 or nonzero), log, command...
  local name="$1" want="$2" log="$3" rc; shift 3
  set +e; "$@" >"$log" 2>&1; rc=$?; set -e
  if { [ "$want" = 0 ] && [ "$rc" -eq 0 ]; } || { [ "$want" != 0 ] && [ "$rc" -ne 0 ]; }; then ok "$name"; else bad "$name (rc $rc)" "$log"; fi
}
has()   { if grep -q -- "$2" "$3"; then ok "$1"; else bad "$1: '$2' missing" "$3"; fi; }
lacks() { if grep -rq -- "$2" "$3"; then bad "$1: '$2' present" ; else ok "$1"; fi; }

# ------------------------------------------------------------------ shellcheck
if command -v shellcheck >/dev/null; then
  expect_rc "shellcheck runner, collector, this test" 0 "$T/sc.log" shellcheck "$RUNNER" "$COLLECT" "${BASH_SOURCE[0]}"
else
  printf '  skip  shellcheck not installed\n'
fi

# ------------------------------------------------------------------ fixture run records
ACCT=111122223333   # AWS documentation example account, synthetic
make_fixture() { # $1 dir
  python3 -I - "$1" "$ACCT" <<'PY'
import hashlib, json, os, sys
runs, acct = sys.argv[1], sys.argv[2]
def w(rel, obj):
    p = os.path.join(runs, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj, indent=2))
def appr(run, method, fp, what, at):
    return {"run_id": run, "app": "llm-gateway-demo", "environment": "dev", "plan_fingerprint": fp,
            "approver": "Owner", "approved_at": at, "ai_recommendation": what, "views_opened": ["summary"], "method": method}
alb = "llm-gateway-demo-alb-1234567890.us-east-1.elb.amazonaws.com"
# old delegated run BEFORE the window: must be ignored
w("20261211T080000Z/approval.json", dict(appr("20261211T080000Z", "delegated", "aa", "approve", "2026-12-11T08:01:00Z"),
  delegation={"delegator": "x", "reason": "old", "scope": "app=llm-gateway-demo", "expires_at": "2026-12-11T10:00:00Z"}))
# deploy (tui) with run.json fingerprint
w("20261212T090000Z/approval.json", appr("20261212T090000Z", "tui", "f" * 64, "approve", "2026-12-12T09:10:00Z"))
w("20261212T090000Z/run.json", {"id": "20261212T090000Z", "plan_fingerprint": "f" * 64, "outcome": "applied 71/71; 4/4 healthy"})
w("20261212T090000Z/trace.jsonl", json.dumps({"event": "endpoint", "url": "http://" + alb + "/health"}) + "\n")
def fault(run, scen, desc, at):
    fp = hashlib.sha256(f"{scen}\nmodel\n{desc}".encode()).hexdigest()
    a = appr(run, "terminal", fp, "demo fault " + scen, at)
    w(run + "/approval.json", a)
    w(run + "/result.json", {"scenario": scen, "service": "model", "approval": a,
      "steps": [{"action": "fault." + scen, "description": desc, "status": "ok", "duration_ns": 123456789012}]})
    w(run + "/actions.log", f"2026-12-12T09:30:00Z $ aws ecs update-service --cluster llm-gateway-demo --service model --desired-count 0 --region us-east-1\n")
def alert(name, changed):
    return [{"name": name, "state": "ALARM", "service": "model", "metric": "RunningTaskCount",
             "state_reason": "arn:aws:cloudwatch:us-east-1:" + acct + ":alarm:" + name, "state_changed": changed}]
def triage(run, rb, params, steps, alarm, changed, started, finished, method=None, healed=True):
    prop_steps = [{"action": a, "description": d} for a, d in steps]
    h = hashlib.sha256(f"{rb}\n{params}\n".encode())
    for a, d in steps: h.update(f"{a}\n{d}\n".encode())
    w(run + "/proposal.json", {"proposal": {"root_cause": "model service desired count is 0", "confidence": "high"},
      "policy": "executable", "runbook": rb, "params": params, "steps": prop_steps})
    r = {"id": run, "app": "llm-gateway-demo", "environment": "dev", "started": started, "finished": finished,
         "proposal": {"root_cause": "model service has 0 running tasks (desired 0) after an UpdateService 4m before the alarm",
                      "confidence": "high"}, "policy": "executable", "runbook": rb, "params": params,
         "alerts": alert(alarm, changed), "action": "runbook"}
    log = "2026-12-12T09:40:00Z $ aws ecs describe-services --cluster llm-gateway-demo --services model --region us-east-1\n"
    if method:
        a = appr(run, method, h.hexdigest(), rb + " " + params, finished)
        w(run + "/approval.json", a)
        r.update(approval=a, healed=healed, outcome="healed by " + rb,
                 steps=[{"action": x, "description": d, "status": "ok", "duration_ns": 5} for x, d in steps])
        log += "2026-12-12T09:41:00Z $ aws ecs update-service --cluster llm-gateway-demo --service model --desired-count 1 --region us-east-1\n"
    else:
        r.update(healed=False, outcome="not approved: approval declined")
    w(run + "/result.json", r)
    w(run + "/actions.log", log)
    w(run + "/evidence.md", f"# Evidence\n\nALB {alb} returned 200 from 203.0.113.7; task arn:aws:ecs:us-east-1:{acct}:task/x; private 10.0.1.5\n")
fault("fault-20261212T093000Z", "model-down", "[demo fault] set desired count of ECS service model from 1 to 0", "2026-12-12T09:30:05Z")
w("watch-20261212T093500Z/trace.jsonl", json.dumps({"event": "alert", "name": "llm-gateway-demo-model-no-running-tasks", "state": "ALARM"}) + "\n")
scale = [("ecs.set_desired_count", "set desired count of ECS service model from 0 to 1"), ("ecs.wait_stable", "wait up to 300s until ECS service model is stable")]
triage("triage-20261212T093600Z", "ecs-scale-service", "service=model count=1", scale, "llm-gateway-demo-model-no-running-tasks",
       "2026-12-12T09:34:00Z", "2026-12-12T09:36:00Z", "2026-12-12T09:38:00Z")
triage("triage-20261212T094000Z", "ecs-scale-service", "service=model count=1", scale, "llm-gateway-demo-model-no-running-tasks",
       "2026-12-12T09:34:00Z", "2026-12-12T09:40:00Z", "2026-12-12T09:44:00Z", method="terminal")
w("20261212T110000Z/approval.json", appr("20261212T110000Z", "tui", "e" * 64, "destroy", "2026-12-12T11:01:00Z"))
w("20261212T110000Z/run.json", {"id": "20261212T110000Z", "plan_fingerprint": "e" * 64, "outcome": "destroyed 71/71"})
PY
  printf 'fault\tdrill1-model-down\tfault-20261212T093000Z\tmodel-down\ntriage\tdrill1-model-down\ttriage-20261212T093600Z\tdecline\ntriage\tdrill1-model-down\ttriage-20261212T094000Z\theal\nalarm_ok\tdrill1-model-down\ttriage-20261212T094000Z\tllm-gateway-demo-model-no-running-tasks\t2026-12-12T09:48:00Z\n' > "$1.drills"
}

collect() { # $1 runs dir, $2 out, extra flags
  local runs="$1" out="$2"; shift 2
  "$COLLECT" --root "$T/root" --runs-dir "$runs" --drills "$runs.drills" --state-dir "$T/state" \
    --results-dir "$T/none" --since 20261212T090000Z --account "$ACCT" --out "$out" "$@"
}
mkdir -p "$T/root/docs/runs" "$T/state"
cp "$ROOT/docs/runs/OWNER-REVIEW.template.md" "$T/root/docs/runs/"

# --- all human: passes, redacts, summarises
make_fixture "$T/good"
expect_rc "collector: all typed human approvals pass" 0 "$T/good.log" collect "$T/good" "$T/out-good"
has   "README has the drill table" "| drill1-model-down | heal | \`llm-gateway-demo-model-no-running-tasks\`" "$T/out-good/README.md"
has   "README records the decline with 0 changes" "1 read-only command(s), 0 change(s)" "$T/out-good/README.md"
has   "README records fingerprint match" "match; executed steps = approved steps" "$T/out-good/README.md"
has   "README records MTTR (alarm 9:34 -> healed 9:44)" "10.0 min" "$T/out-good/README.md"
has   "README records the alarm back to OK" "OK at 2026-12-12T09:48:00Z" "$T/out-good/README.md"
lacks "old delegated run outside the window is not copied" "20261211T080000Z" "$T/out-good"
lacks "account ID redacted" "$ACCT" "$T/out-good"
lacks "ALB hostname redacted" "elb.amazonaws.com" "$T/out-good"
lacks "public IP redacted" "203.0.113.7" "$T/out-good"
has   "private IP kept" "10.0.1.5" "$T/out-good/runs/triage-20261212T094000Z/evidence.md"
has   "OWNER-REVIEW.md created from the template" "## 6. Sign-off" "$T/out-good/OWNER-REVIEW.md"
if python3 -I -c 'import json,sys,glob; [json.load(open(f)) for f in glob.glob(sys.argv[1]+"/runs/*/*.json")]' "$T/out-good"; then
  ok "redacted JSON still parses (durations stay numbers)"; else bad "redacted JSON does not parse"; fi
echo "my notes" >> "$T/out-good/OWNER-REVIEW.md"
expect_rc "collector: re-run keeps the owner's review notes" 0 "$T/good2.log" collect "$T/good" "$T/out-good"
has   "owner's notes preserved" "my notes" "$T/out-good/OWNER-REVIEW.md"

# --- a delegated approval: must fail and write nothing
make_fixture "$T/deleg"
python3 -I - "$T/deleg/triage-20261212T094000Z/approval.json" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p))
r["method"] = "delegated"; r["approver"] = "infra-pilot (delegated by x)"
r["delegation"] = {"delegator": "x", "reason": "r", "scope": "app=llm-gateway-demo env=dev action=runbook", "expires_at": "2026-12-12T18:00:00Z"}
json.dump(r, open(p, "w"))
PY
expect_rc "collector: a delegated approval fails" 3 "$T/deleg.log" collect "$T/deleg" "$T/out-deleg"
has   "failure names the delegated approval" "approval method 'delegated' with a delegation is not a typed human approval" "$T/deleg.log"
if [ ! -e "$T/out-deleg" ] && ! ls "$T"/out-deleg.tmp-* >/dev/null 2>&1; then ok "nothing written on failure"; else bad "output written on failure"; fi

# --- auto-runbook approval: must fail
make_fixture "$T/auto"
sed -i.bak 's/"method": "terminal"/"method": "auto-runbook"/' "$T/auto/triage-20261212T094000Z/approval.json"
expect_rc "collector: an auto-runbook approval fails" 3 "$T/auto.log" collect "$T/auto" "$T/out-auto"

# --- fingerprint mismatch: must fail
make_fixture "$T/fp"
sed -i.bak 's/from 0 to 1/from 0 to 4/' "$T/fp/triage-20261212T094000Z/proposal.json"
expect_rc "collector: approval fingerprint mismatch fails" 3 "$T/fp.log" collect "$T/fp" "$T/out-fp"
has   "failure names the fingerprint" "fingerprint does not match" "$T/fp.log"

# --- declined triage that changed something: must fail
make_fixture "$T/dec"
echo '2026-12-12T09:37:00Z $ aws ecs update-service --cluster c --service model --desired-count 1 --region us-east-1' >> "$T/dec/triage-20261212T093600Z/actions.log"
expect_rc "collector: a declined triage with a change fails" 3 "$T/dec.log" collect "$T/dec" "$T/out-dec"

# --- alarm never back to OK: fails, --allow-alarm-not-ok warns
make_fixture "$T/nok"
grep -v '^alarm_ok' "$T/nok.drills" > "$T/nok.d2" && mv "$T/nok.d2" "$T/nok.drills"
python3 -I - "$T/nok/triage-20261212T094000Z/result.json" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p)); r["alarm_pending"] = ["llm-gateway-demo-model-no-running-tasks"]; json.dump(r, open(p, "w"))
PY
expect_rc "collector: alarm not back to OK fails" 3 "$T/nok.log" collect "$T/nok" "$T/out-nok"
expect_rc "collector: --allow-alarm-not-ok downgrades to a warning" 0 "$T/nok2.log" collect "$T/nok" "$T/out-nok" --allow-alarm-not-ok

# --- triage not started by an alarm: fails
make_fixture "$T/man"
python3 -I - "$T/man/triage-20261212T094000Z/result.json" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p)); r["alerts"] = []; json.dump(r, open(p, "w"))
PY
expect_rc "collector: a triage without an alarm fails" 3 "$T/man.log" collect "$T/man" "$T/out-man"

# ------------------------------------------------------------------ runner (offline paths only)
RR="$T/rroot"; mkdir -p "$RR/stub"
cat > "$RR/stub/aws" <<'EOF'
#!/bin/sh
# stub: answers sts get-caller-identity and the read-only operator IP lookups; anything else is a test failure
case "$*" in
  *"sts get-caller-identity"*) echo "${STUB_ACCOUNT:-999988887777}"; exit 0 ;;
  *"elbv2 describe-load-balancers"*) echo "${STUB_SG:-None}"; exit 0 ;;
  *"ec2 describe-security-groups"*) printf '%s\n' "${STUB_CIDRS:-}"; exit 0 ;;
esac
echo "stub aws: unexpected call: $*" >&2; exit 99
EOF
chmod +x "$RR/stub/aws"
cp "$ROOT/infra-pilot.aws.yaml" "$RR/infra-pilot.aws.yaml"
runner() { # [VAR=value ...] -- runner args; Enter is fed to the step pauses
  local envs=()
  while [ "$1" != "--" ]; do envs+=("$1"); shift; done; shift
  printf '\n\n\n' | env -u AWS_PROFILE -u AWS_ACCESS_KEY_ID -u AWS_SESSION_TOKEN -u INFRA_PILOT_DELEGATED_APPROVAL \
    PATH="$RR/stub:$PATH" FINAL_RUNS_ROOT="$RR" FINAL_RUNS_STATE_DIR="$RR/state" FINAL_RUNS_INFRA_PILOT=/bin/false \
    ${envs[@]+"${envs[@]}"} "$RUNNER" "$@"
}

expect_rc "runner: --help" 0 "$T/r-help.log" runner -- --help
expect_rc "runner: --list" 0 "$T/r-list.log" runner -- --list
has   "--list shows every step" "drill3-bad-deploy" "$T/r-list.log"
expect_rc "runner: --plan" 0 "$T/r-plan.log" runner -- --plan
has   "--plan tells the owner to type no once" "You type: \`no\` when asked" "$T/r-plan.log"
expect_rc "runner: unknown step refused" 1 "$T/r-step.log" runner -- --from nope
expect_rc "runner: AWS_PROFILE=infra-pilot refused" 1 "$T/r-prof.log" runner AWS_PROFILE=infra-pilot -- --account 111122223333 --only preflight
has   "profile refusal message" "AWS_PROFILE=infra-pilot is refused" "$T/r-prof.log"
expect_rc "runner: profile on the deny list refused" 1 "$T/r-prof2.log" runner AWS_PROFILE=org-parent INFRA_PILOT_DENY_PROFILES="other,org-parent" -- --account 111122223333 --only preflight
has   "deny-list refusal message" "AWS_PROFILE=org-parent is refused" "$T/r-prof2.log"
expect_rc "runner: any other named profile refused" 1 "$T/r-prof3.log" runner AWS_PROFILE=some-profile -- --account 111122223333 --only preflight
has   "non-default profile message" "the final run uses the default profile only" "$T/r-prof3.log"
expect_rc "runner: environment credentials refused" 1 "$T/r-cred.log" runner AWS_ACCESS_KEY_ID=AKIAEXAMPLE -- --account 111122223333 --only preflight
has   "credentials refusal message" "credentials are set in the environment" "$T/r-cred.log"
expect_rc "runner: delegation variable refused" 1 "$T/r-dv.log" runner "INFRA_PILOT_DELEGATED_APPROVAL=llm-gateway-demo|2026-12-12T18:00:00Z|x" -- --account 111122223333 --only preflight
has   "delegation variable message" "INFRA_PILOT_DELEGATED_APPROVAL is set" "$T/r-dv.log"
expect_rc "runner: missing account refused" 1 "$T/r-noacct.log" runner -- --only preflight
expect_rc "runner: account mismatch refused" 1 "$T/r-acct.log" runner -- --account 111122223333 --only preflight
has   "account mismatch message (masked)" "not \*\*\*\*3333: refusing" "$T/r-acct.log"
lacks "account never printed in full" "999988887777" "$T/r-acct.log"
if grep -q '^[[:space:]]*profile: default' "$RR/infra-pilot.final-runs.yaml"; then ok "generated config uses profile default"; else bad "generated config profile"; fi
python3 -I -c 'import sys; print(open(sys.argv[1]).read().replace("  delegations: []", "  delegations:\n    - id: live-test\n      revoked: true"), end="")' "$ROOT/infra-pilot.aws.yaml" > "$RR/infra-pilot.aws.yaml"
expect_rc "runner: any delegation grant refused" 1 "$T/r-grant.log" runner -- --account 111122223333 --only preflight
has   "grant refusal message" "approval.delegations must be exactly \[\]" "$T/r-grant.log"

# --- operator IP drift (12 Dec 2026 drill 1b): documentation addresses only, checkip from a file
printf '203.0.113.7\n' > "$T/checkip"
IPURL="FINAL_RUNS_CHECKIP_URL=file://${T// /%20}/checkip"
expect_rc "runner: --check-ip, IP still allowed" 0 "$T/ip-ok.log" runner "$IPURL" STUB_SG=sg-0abc STUB_CIDRS="198.51.100.0/24	203.0.113.7/32" -- --check-ip
has   "allowed IP message" "your public IP is in the stack's operator_cidrs" "$T/ip-ok.log"
expect_rc "runner: --check-ip, IP changed" 1 "$T/ip-bad.log" runner "$IPURL" STUB_SG=sg-0abc STUB_CIDRS="198.51.100.23/32" -- --check-ip
has   "changed IP message" "checks will fail because your IP changed" "$T/ip-bad.log"
has   "changed IP remedy" "TF_VAR_operator_cidrs='\[\"203.0.113.7/32\"\]'" "$T/ip-bad.log"
expect_rc "runner: --check-ip, stack not deployed" 0 "$T/ip-none.log" runner "$IPURL" -- --check-ip
has   "not deployed message" "not deployed" "$T/ip-none.log"
expect_rc "runner: --check-ip, IP unknown is a warning" 0 "$T/ip-unk.log" runner "FINAL_RUNS_CHECKIP_URL=file://${T// /%20}/missing" STUB_SG=sg-0abc STUB_CIDRS="198.51.100.23/32" -- --check-ip
has   "unknown IP warning" "could not detect your public IP" "$T/ip-unk.log"
for f in drill1_model_down drill1_heal drill2_latency drill3_bad_deploy bench; do
  if awk -v f="step_$f() {" 'index($0, f)==1 {s=1; next} s && /^}/ {exit} s && /check_operator_ip/ {found=1} END {exit !found}' "$RUNNER"; then
    ok "step $f checks the operator IP first"; else bad "step $f does not check the operator IP"; fi
done

# 14 Dec final-run regressions: path helpers under a path with spaces, logs tail counted as a read,
# and the resume path that reuses an injected fault instead of injecting it again.
fns="$T/fns.sh"
{ printf '%s\n' 'say(){ printf "%b\n" "$*"; }; py(){ python3 -I - "$@"; }'
  sed -n '/^state_get()/p;/^drill_log()/p;/^dirs_of()/p' "$RUNNER"
  sed -n '/^newest_dir()/,/^}/p;/^unlogged_fault()/,/^}/p;/^resume_fault()/,/^}/p;/^verify_declined()/,/^}/p' "$RUNNER"; } > "$fns"
R="$T/runs dir/app"; mkdir -p "$R/fault-20261214T050147Z" "$R/triage-20261214T051832Z" "$T/state dir"
printf '{"scenario":"model-down","approval":{"approver":"x"},"steps":[{"status":"ok"}]}' > "$R/fault-20261214T050147Z/result.json"
printf '{"outcome":"not approved: approval declined","steps":[{"status":"not-run"}]}' > "$R/triage-20261214T051832Z/result.json"
printf '2026-12-14T05:18:59Z $ aws logs tail /ecs/app/model --since 30m\n2026-12-14T05:19:00Z $ aws logs filter-log-events --log-group-name g\n' > "$R/triage-20261214T051832Z/actions.log"
printf 'since\t20261214T043840Z\tx\n' > "$T/state dir/state"
out="$(RUNS="$R" STATE="$T/state dir/state" STATE_DIR="$T/state dir" DRILLS="$T/state dir/drills.tsv" bash -c '. "$1"
  echo "newest=$(newest_dir fault "")"
  resume_fault drill1-model-down model-down >/dev/null && echo "resumed"
  unlogged_fault model-down >/dev/null || echo "not-twice"
  verify_declined triage-20261214T051832Z' _ "$fns" 2>&1)"
case "$out" in *"newest=fault-20261214T050147Z"*) ok "newest_dir finds a run under a path with spaces" ;; *) bad "newest_dir under a spaced path: $out" ;; esac
case "$out" in *resumed*not-twice*) ok "resume reuses the injected fault once and never twice" ;; *) bad "resume_fault: $out" ;; esac
case "$out" in *"2 read-only command(s), 0 change(s)"*"nothing changed"*) ok "logs tail and filter-log-events count as reads" ;; *) bad "verify_declined: $out" ;; esac

# PERF-12: a step that starts traffic cleans up on EXIT and still stops on Ctrl+C (exit 130).
for f in drill2_latency bench; do
  if awk -v f="step_$f() {" 'index($0, f)==1 {s=1; next} s && /^}/ {exit} s && index($0, "trap cleanup EXIT; trap '\''cleanup; exit 130'\'' INT TERM") {found=1} END {exit !found}' "$RUNNER"; then
    ok "step_$f: cleanup on EXIT, cleanup and exit 130 on INT/TERM"
  else
    bad "step_$f: INT/TERM trap must clean up and exit 130"
  fi
done

printf '\n%d passed, %d failed\n' "$pass" "$failn"
[ "$failn" -eq 0 ]
