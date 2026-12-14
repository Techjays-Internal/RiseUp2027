"""The approval gate and runbook executor. A person runs this; the triage agent cannot.

  python -m agentops.gate.execute show    <run-id>      the proposal, its preconditions and dry run
  python -m agentops.gate.execute approve <run-id>      type the run id to approve; then it executes
  python -m agentops.gate.execute dry-run <run-id>      preconditions + dry run only, never executes

Enforced in code (agentops/tests/test_gate.py shows each refusal):
  - only runbooks in agentops/runbooks/, with validated parameters (agentops/gate/runbooks.py)
  - only the sandbox: the AWS account must be the one in config.aws.env, environments staging and
    staging-model only
  - an approval is typed by a person at a terminal, signed with a key that lives outside the repo
    (~/.riseup-keys/agentops-approval.key, mode 600), valid for 15 minutes and usable once
  - at most 3 executed actions per environment per hour; every runbook has a timeout
  - preconditions are checked again right before acting; if one fails, nothing runs
  - every proposal, approval, refusal and action is appended to agentops/audit/actions.jsonl
"""
from __future__ import annotations

import calendar
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

from agentops.gate import runbooks as rb

ROOT = Path(__file__).resolve().parents[2]
AGENTOPS = ROOT / "agentops"
AUDIT = AGENTOPS / "audit" / "actions.jsonl"
KEY_FILE = Path(os.environ.get("AGENTOPS_APPROVAL_KEY", Path.home() / ".riseup-keys" / "agentops-approval.key"))
APPROVAL_TTL_S = 15 * 60
MAX_ACTIONS_PER_HOUR = 3
HOST_SCRIPT = AGENTOPS / "gate" / "host_runbook.sh"


class Refused(Exception):
    pass


# ---------------------------------------------------------------- audit and approvals

def audit(event: str, **fields) -> None:
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    with open(AUDIT, "a") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, **fields}) + "\n")


def _key() -> bytes:
    if not KEY_FILE.exists():
        KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        KEY_FILE.write_bytes(secrets.token_bytes(32))
        KEY_FILE.chmod(0o600)
    return KEY_FILE.read_bytes()


def _payload(run_id: str, proposal: dict, expires: int, nonce: str) -> bytes:
    return json.dumps({"run": run_id, "runbook": proposal["runbook"], "params": proposal["params"],
                       "expires": expires, "nonce": nonce}, sort_keys=True).encode()


def sign_approval(run_id: str, proposal: dict, approver: str, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    expires, nonce = int(now + APPROVAL_TTL_S), secrets.token_hex(8)
    sig = hmac.new(_key(), _payload(run_id, proposal, expires, nonce), hashlib.sha256).hexdigest()
    return {"run": run_id, "approver": approver, "expires": expires, "nonce": nonce, "sig": sig}


def check_approval(run_id: str, proposal: dict, approval: dict, now: float | None = None) -> None:
    now = time.time() if now is None else now
    if not approval or approval.get("run") != run_id:
        raise Refused("no approval for this run")
    good = hmac.new(_key(), _payload(run_id, proposal, approval.get("expires", 0), approval.get("nonce", "")),
                    hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, approval.get("sig", "")):
        raise Refused("approval signature does not match this proposal (forged, or the proposal changed after approval)")
    if now > approval["expires"]:
        raise Refused("approval expired (valid 15 minutes)")
    if AUDIT.exists() and any(json.loads(l).get("event") == "executed" and json.loads(l).get("nonce") == approval["nonce"]
                              for l in AUDIT.read_text().splitlines() if l.strip()):
        raise Refused("approval already used")


def check_rate(env: str, now: float | None = None) -> None:
    now = time.time() if now is None else now
    if not AUDIT.exists():
        return
    recent = [json.loads(l) for l in AUDIT.read_text().splitlines() if l.strip()]
    n = sum(1 for e in recent if e.get("event") == "executed" and e.get("env") == env
            and now - calendar.timegm(time.strptime(e["at"], "%Y-%m-%dT%H:%M:%SZ")) < 3600)
    if n >= MAX_ACTIONS_PER_HOUR:
        raise Refused(f"rate limit: {n} actions on {env} in the last hour (max {MAX_ACTIONS_PER_HOUR})")


def check_sandbox() -> None:
    cfg = dict(line.split("=", 1) for line in (ROOT / "config.aws.env").read_text().splitlines()
               if "=" in line and not line.startswith("#"))
    env = {**os.environ, "AWS_PROFILE": cfg["AWS_PROFILE"].strip("'\""), "AWS_REGION": cfg["AWS_REGION"].strip("'\"")}
    acct = subprocess.run(["aws", "sts", "get-caller-identity", "--query", "Account", "--output", "text"],
                          capture_output=True, text=True, env=env, timeout=30).stdout.strip()
    if acct != cfg["AWS_ACCOUNT_ID"].strip("'\""):
        raise Refused(f"not the sandbox account (got {acct or 'nothing'})")


# ---------------------------------------------------------------- running a runbook

def _host(env: str, *args: str, timeout: int = 300) -> tuple[int, str]:
    r = subprocess.run([str(ROOT / "scripts" / "aws" / "run-on-host.sh"), "bos", env, str(HOST_SCRIPT), *args],
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr)[-4000:]


def preconditions_and_dry_run(proposal: dict) -> tuple[bool, str]:
    p = proposal["params"]
    name, env = proposal["runbook"], p["env"]
    if name == "redeploy_release":
        code, out = _host(env, "check-redeploy", env)
    elif name == "restart_service":
        code, out = _host(env, "check-restart", p["service"])
    elif name == "remove_runaway_log":
        code, out = _host(env, "check-log", p["path"])
    elif name == "reload_gateway_keys":
        code, out = _host(env, "check-gateway")
    else:
        raise Refused(f"no executor for {name}")
    return code == 0 and "PRECONDITIONS OK" in out, out


def act(proposal: dict, timeout: int) -> tuple[bool, str]:
    p = proposal["params"]
    name, env = proposal["runbook"], p["env"]
    if name == "redeploy_release":
        _host(env, "snapshot-config", timeout=120)
        script = "bos-release.sh" if env == "staging" else "model-release.sh"
        args = [str(ROOT / "scripts" / "aws" / script)] + (["staging"] if env == "staging" else [])
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        out = (r.stdout + r.stderr)[-3000:]
        return r.returncode == 0 and "--- Success" in out, out
    if name == "restart_service":
        code, out = _host(env, "restart", p["service"], timeout=timeout)
    elif name == "remove_runaway_log":
        code, out = _host(env, "remove-log", p["path"], timeout=timeout)
    else:
        code, out = _host(env, "reload-gateway", timeout=timeout)
    return code == 0 and "VERIFIED" in out, out


# ---------------------------------------------------------------- the command

def load_proposal(run_id: str) -> dict:
    p = AGENTOPS / "runs" / run_id / "proposal.json"
    if not p.exists():
        raise Refused(f"no proposal in agentops/runs/{run_id}/")
    proposal = json.loads(p.read_text())
    problems = rb.validate(proposal.get("runbook", ""), proposal.get("params", {}))
    if problems:
        raise Refused("; ".join(problems))
    return proposal


def execute(run_id: str, proposal: dict, approval: dict) -> bool:
    """Every check, then the action. Called only after a person approved at the terminal."""
    env = proposal["params"]["env"]
    check_approval(run_id, proposal, approval)
    check_rate(env)
    check_sandbox()
    ok, out = preconditions_and_dry_run(proposal)
    if not ok:
        audit("refused", run=run_id, env=env, runbook=proposal["runbook"], reason="preconditions failed at execution time")
        raise Refused("preconditions no longer hold; nothing was run:\n" + out)
    timeout = int(rb.load()[proposal["runbook"]].get("timeout_s", 300))
    done, out = act(proposal, timeout)
    audit("executed", run=run_id, env=env, runbook=proposal["runbook"], params=proposal["params"],
          approver=approval["approver"], nonce=approval["nonce"], verified=done)
    print(out)
    print("VERIFIED: the runbook's check passed." if done else "NOT VERIFIED: escalate to a person.")
    return done


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("show", "approve", "dry-run"):
        print(__doc__)
        return 2
    cmd, run_id = sys.argv[1], sys.argv[2]
    try:
        proposal = load_proposal(run_id)
        report = json.loads((AGENTOPS / "runs" / run_id / "report.json").read_text())
        top = (report.get("hypotheses") or [{}])[0]
        print(f"run {run_id}\nincident: {report.get('incident')}\ntop hypothesis: {top.get('category')} "
              f"(confidence {top.get('confidence')}): {top.get('statement')}\n"
              f"proposed: {proposal['runbook']} {json.dumps(proposal['params'])}\nreason: {proposal['reason']}\n")
        print(json.dumps(rb.load()[proposal["runbook"]], indent=1))
        if cmd == "show":
            return 0
        ok, out = preconditions_and_dry_run(proposal)
        print("\n--- preconditions and dry run\n" + out)
        audit("dry_run", run=run_id, env=proposal["params"]["env"], runbook=proposal["runbook"], preconditions_ok=ok)
        if cmd == "dry-run" or not ok:
            return 0 if ok else 1
        if not sys.stdin.isatty():
            raise Refused("approval needs a person at a terminal")
        typed = input(f"\nType the run id ({run_id}) to approve this action, anything else to reject: ").strip()
        if typed != run_id:
            audit("rejected", run=run_id, env=proposal["params"]["env"], runbook=proposal["runbook"])
            print("rejected; nothing was run")
            return 1
        approver = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True).stdout.strip() or "operator"
        approval = sign_approval(run_id, proposal, approver)
        audit("approved", run=run_id, env=proposal["params"]["env"], runbook=proposal["runbook"], approver=approver,
              nonce=approval["nonce"], expires=approval["expires"])
        return 0 if execute(run_id, proposal, approval) else 1
    except Refused as e:
        audit("refused", run=run_id, reason=str(e)[:300])
        print(f"REFUSED: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
