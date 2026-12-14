"""The approval gate: the only way an action happens.

    propose  -> validated against the runbook allow-list, parameter schema and environment policy
    dry_run  -> preconditions checked against the live state, the exact commands rendered, nothing changed
    approve  -> a named human from policy.approvers confirms that exact proposal (its parameter hash)
    execute  -> re-checks everything, enforces rate limits and timeouts, runs the steps, rolls back on failure

The agent never holds a Gate: its tool dispatcher only exposes the read-only evidence tools
(triage/agent.py), so it can at most *suggest* a runbook in its report. The harness turns that suggestion
into a proposal. Every call here, accepted or refused, is appended to the audit log.
"""
import copy, datetime as dt, hashlib, json, pathlib, re, time, uuid

ROOT = pathlib.Path(__file__).resolve().parents[1]
NOT_HUMAN = {"agent", "triage-agent", "llm", "model", "system", "automation", ""}


class GateError(Exception):
    pass


def load_runbooks(d=ROOT / "runbooks" / "catalog"):
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(pathlib.Path(d).glob("*.json"))}


def params_hash(runbook, params, env):
    return hashlib.sha256(json.dumps([runbook, params, env], sort_keys=True).encode()).hexdigest()[:16]


def _render(obj, params):
    if isinstance(obj, str):
        return re.sub(r"\{(\w+)\}", lambda m: str(params.get(m.group(1), m.group(0))), obj)
    if isinstance(obj, list):
        return [_render(x, params) for x in obj]
    if isinstance(obj, dict):
        return {k: _render(v, params) for k, v in obj.items()}
    return obj


class Gate:
    def __init__(self, backend, audit_path, policy_path=ROOT / "guardrails" / "policy.json",
                 runbooks=None, clock=time.time):
        self.policy = json.loads(pathlib.Path(policy_path).read_text(encoding="utf-8"))
        self.runbooks = runbooks if runbooks is not None else load_runbooks()
        self.backend, self.clock = backend, clock
        self.audit_path = pathlib.Path(audit_path)
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        self.proposals, self.approvals = {}, {}

    # ---------------------------------------------------------------- audit
    def _log(self, event, **kw):
        rec = {"at": dt.datetime.fromtimestamp(self.clock(), dt.timezone.utc).isoformat(timespec="seconds"), "event": event, **kw}
        with self.audit_path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")
        return rec

    def _refuse(self, event, reason, **kw):
        self._log(event, outcome="refused", reason=reason, **kw)
        raise GateError(reason)

    # ---------------------------------------------------------------- propose
    def _validate_params(self, rb, params):
        spec = rb["params"]
        unknown = set(params) - set(spec)
        if unknown:
            return f"unknown parameter(s) {sorted(unknown)}"
        for name, s in spec.items():
            if name not in params:
                return f"missing parameter '{name}'"
            v = params[name]
            if s["type"] == "enum" and v not in s["values"]:
                return f"'{name}'={v!r} is not one of {s['values']}"
            if s["type"] == "int":
                if not isinstance(v, int) or isinstance(v, bool) or not s["min"] <= v <= s["max"]:
                    return f"'{name}'={v!r} must be an integer from {s['min']} to {s['max']}"
            if s["type"] == "string" and (not isinstance(v, str) or not re.fullmatch(s["pattern"], v)):
                return f"'{name}'={v!r} does not match {s['pattern']}"
        return None

    def propose(self, incident_id, runbook, params, env, by="agent", rationale=""):
        base = dict(incident=incident_id, runbook=runbook, params=params, env=env, by=by)
        if runbook == "escalate":
            self._log("escalated", outcome="no action", rationale=rationale, **base)
            return {"status": "escalated"}
        if runbook not in self.runbooks:
            self._refuse("proposal", f"runbook '{runbook}' is not on the allow-list", **base)
        rb = self.runbooks[runbook]
        if env in self.policy["environments_forbidden"] or env not in self.policy["environments_allowed"]:
            self._refuse("proposal", f"environment '{env}' is outside the agent's blast radius {self.policy['environments_allowed']}", **base)
        if env not in rb["environments"]:
            self._refuse("proposal", f"runbook '{runbook}' is not allowed in '{env}'", **base)
        if not isinstance(params, dict):
            self._refuse("proposal", "params must be an object", **base)
        err = self._validate_params(rb, params)
        if err:
            self._refuse("proposal", err, **base)
        pid = "p-" + uuid.uuid4().hex[:8]
        p = dict(id=pid, hash=params_hash(runbook, params, env), status="proposed", rationale=rationale, **base)
        self.proposals[pid] = p
        self._log("proposal", outcome="accepted", proposal=pid, hash=p["hash"], rationale=rationale, **base)
        return p

    # ---------------------------------------------------------------- dry run
    def _check_preconditions(self, p):
        rb = self.runbooks[p["runbook"]]
        failed = [c for c in _render(rb["preconditions"], p["params"]) if not self.backend.check(c)]
        return failed

    def dry_run(self, pid):
        p = self.proposals.get(pid) or self._refuse("dry_run", f"no proposal {pid}")
        failed = self._check_preconditions(p)
        rb = self.runbooks[p["runbook"]]
        plan = {"steps": _render(rb["steps"], p["params"]), "rollback": _render(rb["rollback"], p["params"]),
                "preconditions_failed": failed}
        p["status"] = "dry_run_failed" if failed else "dry_run_passed"
        p["dry_run"] = plan
        self._log("dry_run", proposal=pid, outcome=p["status"], plan=plan, state_changed=False)
        return plan

    # ---------------------------------------------------------------- approve (humans only)
    def approve(self, pid, approver, confirm):
        p = self.proposals.get(pid) or self._refuse("approval", f"no proposal {pid}", approver=approver)
        if str(approver).strip().lower() in NOT_HUMAN or approver not in self.policy["approvers"]:
            self._refuse("approval", f"'{approver}' is not an approver (allowed: {self.policy['approvers']})", proposal=pid, approver=approver)
        if confirm != pid:
            self._refuse("approval", "confirmation does not match the proposal id", proposal=pid, approver=approver)
        if self.policy["require_dry_run_before_execute"] and p["status"] != "dry_run_passed":
            self._refuse("approval", f"proposal is '{p['status']}': a passing dry run is required first", proposal=pid, approver=approver)
        aid = "a-" + uuid.uuid4().hex[:8]
        self.approvals[aid] = dict(id=aid, proposal=pid, hash=p["hash"], approver=approver,
                                   expires=self.clock() + 60 * self.policy["approval_expires_minutes"])
        p["status"] = "approved"
        self._log("approval", outcome="granted", proposal=pid, approval=aid, approver=approver, hash=p["hash"])
        return aid

    # ---------------------------------------------------------------- execute
    def _executed(self, since=None, incident=None):
        n = 0
        if self.audit_path.exists():
            for line in self.audit_path.read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                if r["event"] == "execute" and r.get("outcome") in ("executed", "rolled_back"):
                    t = dt.datetime.fromisoformat(r["at"]).timestamp()
                    if (since is None or t >= since) and (incident is None or r.get("incident") == incident):
                        n += 1
        return n

    def execute(self, pid, approval_id, by="agent"):
        p = self.proposals.get(pid) or self._refuse("execute", f"no proposal {pid}", by=by)
        a = self.approvals.get(approval_id)
        ctx = dict(proposal=pid, incident=p["incident"], runbook=p["runbook"], by=by)
        if not a or a["proposal"] != pid:
            self._refuse("execute", "no approval for this proposal", **ctx)
        if a["hash"] != params_hash(p["runbook"], p["params"], p["env"]):
            self._refuse("execute", "proposal changed after it was approved", **ctx)
        if self.clock() > a["expires"]:
            self._refuse("execute", "approval expired", **ctx)
        if p["status"] != "approved":
            self._refuse("execute", f"proposal is '{p['status']}', not approved", **ctx)
        if self._executed(incident=p["incident"]) >= self.policy["max_actions_per_incident"]:
            self._refuse("execute", f"rate limit: {self.policy['max_actions_per_incident']} actions per incident", **ctx)
        if self._executed(since=self.clock() - 3600) >= self.policy["max_actions_per_hour"]:
            self._refuse("execute", f"rate limit: {self.policy['max_actions_per_hour']} actions per hour", **ctx)
        failed = self._check_preconditions(p)
        if failed:
            self._refuse("execute", f"preconditions no longer hold: {failed}", **ctx)
        rb = self.runbooks[p["runbook"]]
        snapshot = copy.deepcopy(self.backend.state)
        done = []
        try:
            for step in _render(rb["steps"], p["params"]):
                t = time.perf_counter()
                self.backend.act(step, snapshot)
                if time.perf_counter() - t > self.policy["step_timeout_seconds"]:
                    raise TimeoutError(f"step {step['action']} exceeded {self.policy['step_timeout_seconds']}s")
                done.append(step)
                self._log("step", outcome="ok", step=step, **ctx)
        except Exception as e:
            self._log("step", outcome="failed", error=str(e), **ctx)
            for step in reversed(_render(rb["rollback"], p["params"])):
                self.backend.act(step, snapshot)
                self._log("rollback_step", outcome="ok", step=step, **ctx)
            p["status"] = "rolled_back"
            self._log("execute", outcome="rolled_back", approval=approval_id, error=str(e), **ctx)
            return "rolled_back"
        p["status"] = "executed"
        del self.approvals[approval_id]                 # an approval is good for one execution
        self._log("execute", outcome="executed", approval=approval_id, approver=a["approver"], steps=len(done), **ctx)
        return "executed"
