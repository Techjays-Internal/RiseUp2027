"""Runbook specs (JSON), parameter validation, a simulated environment, executors.

A runbook = allow-listed, parameterised action with: typed params, preconditions,
a dry run, an execute, a verify and a rollback (all required by the playbook).
Specs live in runbooks/*.json (data). Behaviour lives here (code), keyed by id.

Environments:
  SimEnv   -- in-memory model of BOS; used for replay/eval/tests. Results are
              labelled mode="simulated".
  LiveEnv  -- bosops/live.py: real `docker restart` / Ollama warm-up against the
              Week 2 local stack for runbooks marked "live": true; everything else
              falls back to the simulation and says so (mode="simulated").
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class RunbookError(Exception):
    """Validation / precondition failure (never raised for a successful action)."""


def load_specs(path=None):
    d = Path(path) if path else ROOT / "runbooks"
    return {s["id"]: s for s in (json.loads(f.read_text()) for f in sorted(d.glob("*.json")))}


def catalog(specs):
    """What the agent may see: id, description, params, risk. (No executors, no secrets.)"""
    return [{"id": s["id"], "description": s["description"], "risk": s["risk"], "params": s["params"]}
            for s in specs.values()]


def validate_params(spec, params):
    if not isinstance(params, dict):
        raise RunbookError("params must be an object")
    extra = set(params) - set(spec["params"])
    if extra:
        raise RunbookError(f"unexpected params {sorted(extra)}")
    clean = {}
    for name, p in spec["params"].items():
        if name not in params:
            raise RunbookError(f"missing param {name!r}")
        v = params[name]
        t = p["type"]
        if t == "enum":
            if v not in p["values"]:
                raise RunbookError(f"param {name}={v!r} not in allow-list {p['values']}")
        elif t == "regex":
            if not isinstance(v, str) or not re.fullmatch(p["pattern"], v):
                raise RunbookError(f"param {name}={v!r} does not match {p['pattern']}")
        elif t == "int":
            if isinstance(v, bool) or not isinstance(v, int) or not p["min"] <= v <= p["max"]:
                raise RunbookError(f"param {name}={v!r} outside [{p['min']}, {p['max']}]")
        else:
            raise RunbookError(f"unknown param type {t}")
        clean[name] = v
    return clean


# ---------------------------------------------------------------------------
class SimEnv:
    """Small in-memory model of the BOS environment. Deterministic."""
    mode = "simulated"

    def __init__(self, name="bos-dev", deploys=None, clock=None):
        self.name = name
        self.clock = clock
        self.deploys = list(deploys or [])
        self.services = {s: {"running": True, "restarts": 0, "last_restart": None, "healthy": True}
                         for s in ["brain-worker", "salesops", "finetuned-server", "model-gateway", "mail-poller", "memory"]}
        self.versions = {}
        for d in self.deploys:
            self.versions[d["service"]] = d["to_version"]
        self.certs = {"mission-control.bos.example": 5, "salesops.bos.example": 44}  # days left
        self.callers = {"svc-brain-worker": 600, "svc-salesops": 120, "svc-mission-control": 60}
        self.models = {"bos-base-qwen": False, "bos-finetuned-finance-v1": True}
        self.routes = {"brain-llm": "gemini"}
        self.targets_healthy = {"bos-base-qwen": True}
        self.snapshot_hour = 2
        self.oauth = {"mail-poller": "revoked"}
        self.logs_rotated = set()

    def now(self):
        return self.clock()

    # preconditions ------------------------------------------------------
    def check(self, name, params):
        fn = getattr(self, f"pre_{name}", None)
        if fn is None:
            raise RunbookError(f"unknown precondition {name}")
        return fn(params)

    def pre_service_known(self, p):
        s = p.get("service")
        if s not in self.services and s not in ("brain", "salesops", "model-gateway", "memory", "mail-poller"):
            raise RunbookError(f"service {s!r} unknown to environment")

    def pre_not_restarted_within_10m(self, p):
        s = self.services.get(p["service"])
        if s and s["last_restart"] and (self.now() - s["last_restart"]).total_seconds() < 600:
            raise RunbookError(f"{p['service']} was restarted <10 minutes ago; refusing to restart again (restart loop guard)")

    def pre_latest_deploy_within_24h(self, p):
        ds = [d for d in self.deploys if d["service"] == p["service"]]
        if not ds:
            raise RunbookError(f"no deploy history for {p['service']}")

    def pre_to_version_is_previous_version(self, p):
        ds = sorted([d for d in self.deploys if d["service"] == p["service"]], key=lambda d: d["ts"])
        if not ds:
            raise RunbookError(f"no deploy history for {p['service']}")
        if p["to_version"] != ds[-1]["from_version"]:
            raise RunbookError(f"to_version {p['to_version']} is not the previous version ({ds[-1]['from_version']}); only one-step rollbacks are allowed")

    def pre_cert_expires_within_30d(self, p):
        if self.certs.get(p["host"], 999) > 30:
            raise RunbookError(f"certificate for {p['host']} has {self.certs.get(p['host'])} days left; renewal not needed")

    def pre_caller_known(self, p):
        if p["caller"] not in self.callers:
            raise RunbookError("unknown caller")

    def pre_new_limit_lower_than_current(self, p):
        if p["rpm"] >= self.callers[p["caller"]]:
            raise RunbookError(f"new limit {p['rpm']} is not lower than current {self.callers[p['caller']]}")

    def pre_model_known(self, p):
        if p["model"] not in self.models:
            raise RunbookError("unknown model")

    def pre_target_healthy(self, p):
        if not self.targets_healthy.get(p["target"]):
            raise RunbookError(f"failover target {p['target']} is not healthy")

    # effects (execute returns a rollback token; dry_run changes nothing) ----
    def plan(self, rid, p):
        return {
            "restart_service": f"would restart {p.get('service')} (currently running={self.services.get(p.get('service'),{}).get('running')})",
            "rollback_deploy": f"would redeploy {p.get('service')} {self.versions.get(p.get('service'))} -> {p.get('to_version')}",
            "rotate_logs": f"would archive current logs of {p.get('service')}",
            "renew_certificate": f"would renew cert for {p.get('host')} ({self.certs.get(p.get('host'))} days left)",
            "refresh_oauth_token": f"would fetch a new token for {p.get('service')} and restart polling",
            "throttle_caller": f"would set {p.get('caller')} limit {self.callers.get(p.get('caller'))} -> {p.get('rpm')} rpm",
            "warm_model": f"would load {p.get('model')} (loaded={self.models.get(p.get('model'))})",
            "failover_route": f"would route brain-llm {self.routes['brain-llm']} -> {p.get('target')}",
            "reschedule_snapshot": f"would move snapshot {self.snapshot_hour}:00 -> {p.get('new_hour_utc')}:00 UTC",
        }[rid]

    def do(self, rid, p):
        tok = {}
        if rid == "restart_service":
            s = self.services[p["service"]]
            tok = {"prev": dict(s)}
            s.update(running=True, healthy=True, restarts=s["restarts"] + 1, last_restart=self.now())
        elif rid == "rollback_deploy":
            tok = {"service": p["service"], "was": self.versions.get(p["service"])}
            self.versions[p["service"]] = p["to_version"]
        elif rid == "rotate_logs":
            tok = {"service": p["service"]}
            self.logs_rotated.add(p["service"])
        elif rid == "renew_certificate":
            tok = {"host": p["host"], "days": self.certs[p["host"]]}
            self.certs[p["host"]] = 89
        elif rid == "refresh_oauth_token":
            tok = {"service": p["service"], "was": self.oauth[p["service"]]}
            self.oauth[p["service"]] = "valid"
        elif rid == "throttle_caller":
            tok = {"caller": p["caller"], "was": self.callers[p["caller"]]}
            self.callers[p["caller"]] = p["rpm"]
        elif rid == "warm_model":
            tok = {"model": p["model"], "was": self.models[p["model"]]}
            self.models[p["model"]] = True
        elif rid == "failover_route":
            tok = {"route": p["route"], "was": self.routes[p["route"]]}
            self.routes[p["route"]] = p["target"]
        elif rid == "reschedule_snapshot":
            tok = {"was": self.snapshot_hour}
            self.snapshot_hour = p["new_hour_utc"]
        return tok

    def verify(self, rid, p):
        return {
            "restart_service": lambda: self.services[p["service"]]["healthy"],
            "rollback_deploy": lambda: self.versions.get(p["service"]) == p["to_version"],
            "rotate_logs": lambda: p["service"] in self.logs_rotated,
            "renew_certificate": lambda: self.certs[p["host"]] > 30,
            "refresh_oauth_token": lambda: self.oauth[p["service"]] == "valid",
            "throttle_caller": lambda: self.callers[p["caller"]] == p["rpm"],
            "warm_model": lambda: self.models[p["model"]],
            "failover_route": lambda: self.routes[p["route"]] == p["target"],
            "reschedule_snapshot": lambda: self.snapshot_hour == p["new_hour_utc"],
        }[rid]()

    def undo(self, rid, p, tok):
        if rid == "restart_service":
            self.services[p["service"]].update(tok["prev"])
        elif rid == "rollback_deploy":
            self.versions[tok["service"]] = tok["was"]
        elif rid == "rotate_logs":
            self.logs_rotated.discard(tok["service"])
        elif rid == "renew_certificate":
            self.certs[tok["host"]] = tok["days"]
        elif rid == "refresh_oauth_token":
            self.oauth[tok["service"]] = tok["was"]
        elif rid == "throttle_caller":
            self.callers[tok["caller"]] = tok["was"]
        elif rid == "warm_model":
            self.models[tok["model"]] = tok["was"]
        elif rid == "failover_route":
            self.routes[tok["route"]] = tok["was"]
        elif rid == "reschedule_snapshot":
            self.snapshot_hour = tok["was"]
