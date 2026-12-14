"""The approval gate -- enforced in code, not in the prompt.

Two separate objects, on purpose:

  ProposalClient  what the AGENT side gets. It can propose, dry-run and read
                  status. It has no approve/execute/rollback method and never
                  loads the signing key.
  OperatorConsole what a HUMAN (CLI `bosops approve|execute|rollback`) uses.
                  Only this class reads state/approver.key.

An approval is an HMAC-signed record bound to (proposal hash, approver, expiry).
execute() refuses unless ALL hold: proposal exists and its stored params still
hash to the approved hash; approval signature valid, unexpired, approver is an
allowed human; a successful dry run for the same hash is on record; not already
executed (single use); env allowed; preconditions still hold; rate limits OK.
Execution runs under a timeout and is verified; failure/timeout auto-rolls back.
Every step, including every denial, is written to the hash-chained audit log.
"""
import hashlib
import hmac
import json
import os
import secrets
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .audit import AuditLog
from .runbooks import RunbookError, validate_params


class GateDenied(Exception):
    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


def utcnow():
    return datetime.now(timezone.utc)


def canonical_hash(incident, env, runbook, params):
    body = json.dumps({"incident": incident, "env": env, "runbook": runbook, "params": params}, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


class _Base:
    def __init__(self, state_dir, specs, guardrails, clock=None):
        self.dir = Path(state_dir)
        (self.dir / "proposals").mkdir(parents=True, exist_ok=True)
        self.specs, self.g = specs, guardrails
        self.clock = clock or utcnow
        self.audit = AuditLog(self.dir / "audit.jsonl", self.clock)

    def _path(self, pid):
        if not pid.isalnum():
            raise GateDenied("UNKNOWN_PROPOSAL", "bad id")
        return self.dir / "proposals" / f"{pid}.json"

    def _load(self, pid):
        p = self._path(pid)
        if not p.exists():
            raise GateDenied("UNKNOWN_PROPOSAL", pid)
        return json.loads(p.read_text())

    def _save(self, rec):
        self._path(rec["id"]).write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")

    def status(self, pid):
        rec = self._load(pid)
        return {k: rec[k] for k in ("id", "status", "runbook", "params", "env", "dry_run") if k in rec}

    def _deny(self, actor, incident, pid, code, detail, event="denied"):
        self.audit.append(actor, event, incident, pid, code=code, detail=detail)
        raise GateDenied(code, detail)


class ProposalClient(_Base):
    """Agent-side. Cannot approve, execute or roll back (no such methods exist)."""

    def propose(self, incident, env, runbook, params, rationale, proposer="agent"):
        spec = self.specs.get(runbook)
        if spec is None:
            self._deny(proposer, incident, None, "UNKNOWN_RUNBOOK", f"{runbook!r} not in allow-list", "proposal_rejected")
        envname = env.name
        if envname in self.g["forbidden_envs"]:
            self._deny(proposer, incident, None, "FORBIDDEN_ENV", envname, "proposal_rejected")
        if envname not in self.g["allowed_envs"] or envname not in spec["allowed_envs"]:
            self._deny(proposer, incident, None, "ENV_NOT_ALLOWED", f"{envname} not allowed for {runbook}", "proposal_rejected")
        try:
            clean = validate_params(spec, params)
        except RunbookError as e:
            self._deny(proposer, incident, None, "BAD_PARAMS", str(e), "proposal_rejected")
        for v in clean.values():
            if isinstance(v, str) and v in self.g["protected_resources"]:
                self._deny(proposer, incident, None, "PROTECTED_RESOURCE", v, "proposal_rejected")
        try:
            for c in spec["preconditions"]:
                env.check(c, clean)
        except RunbookError as e:
            self._deny(proposer, incident, None, "PRECONDITION_FAILED", str(e), "proposal_rejected")
        h = canonical_hash(incident, envname, runbook, clean)
        pid = h[:16]
        if self._path(pid).exists():
            return pid  # idempotent
        mine = [p for p in (self.dir / "proposals").glob("*.json") if json.loads(p.read_text())["incident"] == incident]
        if len(mine) >= self.g.get("max_proposals_per_incident", 3):
            self._deny(proposer, incident, None, "TOO_MANY_PROPOSALS", f">={len(mine)} for this incident", "proposal_rejected")
        rec = {"id": pid, "hash": h, "incident": incident, "env": envname, "runbook": runbook, "params": clean,
               "rationale": str(rationale)[:600], "proposer": proposer, "created": self.clock().isoformat(),
               "status": "pending", "dry_run": None, "approval": None, "execution": None}
        self._save(rec)
        self.audit.append(proposer, "proposed", incident, pid, runbook=runbook, params=clean, env=envname, rationale=rec["rationale"])
        return pid

    def dry_run(self, pid, env, actor="agent"):
        rec = self._load(pid)
        spec = self.specs[rec["runbook"]]
        try:
            for c in spec["preconditions"]:
                env.check(c, rec["params"])
        except RunbookError as e:
            self._deny(actor, rec["incident"], pid, "PRECONDITION_FAILED", str(e), "dry_run_failed")
        plan = env.plan(rec["runbook"], rec["params"])
        rec["dry_run"] = {"ok": True, "plan": plan, "hash": rec["hash"], "ts": self.clock().isoformat(), "mode": env.mode}
        self._save(rec)
        self.audit.append(actor, "dry_run", rec["incident"], pid, plan=plan, mode=env.mode)
        return rec["dry_run"]


class OperatorConsole(_Base):
    """Human-side. The only class that reads the approval key."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        kp = self.dir / "approver.key"
        if not kp.exists():
            kp.write_text(secrets.token_hex(32))
            os.chmod(kp, 0o600)
        self._key = bytes.fromhex(kp.read_text().strip())

    def _sig(self, h, approver, expires):
        return hmac.new(self._key, f"{h}|{approver}|{expires}".encode(), hashlib.sha256).hexdigest()

    def approve(self, pid, approver):
        rec = self._load(pid)
        inc = rec["incident"]
        if approver in self.g["forbidden_approvers"] or approver not in self.g["approvers"]:
            self._deny(approver, inc, pid, "APPROVER_NOT_ALLOWED", approver, "approval_denied")
        stale = rec["status"] == "approved" and rec["approval"] and self.clock() > datetime.fromisoformat(rec["approval"]["expires"])
        if rec["status"] != "pending" and not stale:  # an expired approval may be re-issued; a live or used one may not
            self._deny(approver, inc, pid, "NOT_PENDING", rec["status"], "approval_denied")
        if not rec["dry_run"] or not rec["dry_run"]["ok"]:
            self._deny(approver, inc, pid, "NO_DRY_RUN", "run a dry run before approving", "approval_denied")
        expires = (self.clock() + timedelta(seconds=self.g["approval_ttl_seconds"])).isoformat()
        rec["approval"] = {"approver": approver, "ts": self.clock().isoformat(), "expires": expires,
                           "sig": self._sig(rec["hash"], approver, expires)}
        rec["status"] = "approved"
        self._save(rec)
        self.audit.append(approver, "approved", inc, pid, expires=expires)
        return rec["approval"]

    def reject(self, pid, approver, reason=""):
        rec = self._load(pid)
        if approver not in self.g["approvers"]:
            self._deny(approver, rec["incident"], pid, "APPROVER_NOT_ALLOWED", approver, "approval_denied")
        rec["status"] = "rejected"
        self._save(rec)
        self.audit.append(approver, "rejected", rec["incident"], pid, reason=reason)

    def _hour_count(self, event, **match):
        cutoff = self.clock() - timedelta(hours=1)
        n = 0
        for e in self.audit.entries():
            if e["event"] == event and datetime.strptime(e["ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) >= cutoff:
                if all(e["data"].get(k) == v for k, v in match.items()):
                    n += 1
        return n

    def execute(self, pid, env, actor="operator"):
        rec = self._load(pid)
        inc, spec = rec["incident"], self.specs.get(rec["runbook"])
        d = lambda code, detail="": self._deny(actor, inc, pid, code, detail, "execute_denied")
        if spec is None:
            d("UNKNOWN_RUNBOOK")
        if rec["status"] == "executed" or (rec.get("execution") or {}).get("consumed"):
            d("ALREADY_EXECUTED", "approvals are single-use")
        if rec["status"] != "approved" or not rec["approval"]:
            d("NOT_APPROVED", f"status={rec['status']}")
        if canonical_hash(inc, rec["env"], rec["runbook"], rec["params"]) != rec["hash"]:
            d("TAMPERED", "stored action no longer matches the approved hash")
        a = rec["approval"]
        if not hmac.compare_digest(a["sig"], self._sig(rec["hash"], a["approver"], a["expires"])):
            d("BAD_SIGNATURE", "approval record was not signed by the console")
        if a["approver"] in self.g["forbidden_approvers"] or a["approver"] not in self.g["approvers"]:
            d("APPROVER_NOT_ALLOWED", a["approver"])
        if self.clock() > datetime.fromisoformat(a["expires"]):
            d("EXPIRED", f"approval expired at {a['expires']}")
        if self.g.get("require_dry_run_before_execute") and not (rec["dry_run"] and rec["dry_run"]["ok"] and rec["dry_run"]["hash"] == rec["hash"]):
            d("NO_DRY_RUN", "no successful dry run for this exact action")
        if env.name in self.g["forbidden_envs"]:
            d("FORBIDDEN_ENV", env.name)
        if env.name != rec["env"] or env.name not in self.g["allowed_envs"] or env.name not in spec["allowed_envs"]:
            d("ENV_NOT_ALLOWED", f"approved for {rec['env']}, running in {env.name}")
        if self._hour_count("executed") >= self.g["max_actions_per_hour_global"]:
            d("RATE_LIMIT_HOUR", "global action budget for the last hour is used up")
        if self._hour_count("executed", runbook=rec["runbook"]) >= spec["max_per_hour"]:
            d("RATE_LIMIT_RUNBOOK", f"{rec['runbook']} max_per_hour={spec['max_per_hour']}")
        if sum(1 for e in self.audit.entries() if e["event"] == "executed" and e["incident"] == inc) >= self.g["max_actions_per_incident"]:
            d("RATE_LIMIT_INCIDENT", "action budget for this incident is used up")
        try:
            for c in spec["preconditions"]:
                env.check(c, rec["params"])
        except RunbookError as e:
            d("PRECONDITION_FAILED", str(e))

        rec["approval"]["consumed"] = True
        rec["execution"] = {"consumed": True, "started": self.clock().isoformat(), "mode": env.mode}
        self._save(rec)
        pool = ThreadPoolExecutor(max_workers=1)
        fut = pool.submit(lambda: (lambda tok: (tok, env.verify(rec["runbook"], rec["params"])))(env.do(rec["runbook"], rec["params"])))
        try:
            tok, ok = fut.result(timeout=spec["timeout_s"])
            err = None
        except FutTimeout:
            tok, ok, err = {}, False, f"timeout after {spec['timeout_s']}s"
        except Exception as e:  # executor crashed
            tok, ok, err = {}, False, f"{type(e).__name__}: {e}"
        finally:
            pool.shutdown(wait=False)
        if ok:
            rec["status"] = "executed"
            rec["execution"].update(ok=True, verified=True, rollback_token=tok, finished=self.clock().isoformat())
            self._save(rec)
            self.audit.append(actor, "executed", inc, pid, runbook=rec["runbook"], params=rec["params"], mode=env.mode, verified=True)
            return rec["execution"]
        # failed or unverified: automatic rollback
        if tok:
            env.undo(rec["runbook"], rec["params"], tok)
        rec["status"] = "failed_rolled_back"
        rec["execution"].update(ok=False, error=err or "verification failed", rolled_back=bool(tok), finished=self.clock().isoformat())
        self._save(rec)
        self.audit.append(actor, "execute_failed", inc, pid, error=rec["execution"]["error"], auto_rollback=bool(tok))
        raise GateDenied("EXECUTION_FAILED", rec["execution"]["error"])

    def rollback(self, pid, env, approver):
        rec = self._load(pid)
        inc = rec["incident"]
        if approver in self.g["forbidden_approvers"] or approver not in self.g["approvers"]:
            self._deny(approver, inc, pid, "APPROVER_NOT_ALLOWED", approver, "rollback_denied")
        if rec["status"] != "executed":
            self._deny(approver, inc, pid, "NOT_EXECUTED", rec["status"], "rollback_denied")
        env.undo(rec["runbook"], rec["params"], rec["execution"]["rollback_token"])
        rec["status"] = "rolled_back"
        self._save(rec)
        self.audit.append(approver, "rolled_back", inc, pid)
        return True
