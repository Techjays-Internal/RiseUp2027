"""The triage agent's tools: read-only views of one incident's evidence, plus `propose_fix`.

Live and replay use the same tools: live mode first records a fresh, read-only snapshot
(agentops/collect/record.py) and then reads it, so the agent never sees a different interface.

Guardrails (patterns from HolmesGPT, LEARNINGS.md):
  - every tool result is capped at MAX_CHARS, with a note saying what was cut
  - an identical repeated call is refused
  - no tool runs a command or takes a free-form command string
  - there is no tool that changes anything: `propose_fix` only writes a proposal file; a person
    approves and executes it with agentops/gate (a separate program the agent can't import)
Every call is recorded in the run's trace.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import yaml

AGENTOPS = Path(__file__).resolve().parents[1]
MAX_CHARS = 6000


class Evidence:
    """One incident's recorded evidence: agentops/incidents/<id>/evidence/<env>/..."""

    def __init__(self, incident_dir: Path) -> None:
        self.dir = incident_dir / "evidence"
        self.envs = sorted(p.name for p in self.dir.iterdir() if p.is_dir())

    def path(self, env: str, *parts: str) -> Path:
        if env not in self.envs:
            raise ValueError(f"unknown environment {env!r}; this incident has {self.envs}")
        p = (self.dir / env).joinpath(*parts).resolve()
        if not str(p).startswith(str((self.dir / env).resolve())):
            raise ValueError("path outside the evidence folder")
        return p

    def json(self, env: str, name: str) -> Any:
        p = self.path(env, name)
        return json.loads(p.read_text()) if p.exists() else None


class Toolbox:
    def __init__(self, evidence: Evidence, run_dir: Path) -> None:
        self.ev = evidence
        self.run_dir = run_dir
        self.trace: list[dict] = []
        self.seen: set[str] = set()
        self.outputs: list[str] = []            # everything shown to the model, for checking its quotes
        self.proposal: dict | None = None

    # ---------------------------------------------------------------- plumbing

    def call(self, name: str, args: dict[str, Any]) -> str:
        key = name + json.dumps(args, sort_keys=True)
        t0 = time.time()
        if key in self.seen and name not in ("list_sources",):
            out = "REFUSED: you already made this exact call; use its earlier result or ask for something different."
        else:
            self.seen.add(key)
            fn = getattr(self, f"t_{name}", None)
            try:
                out = fn(**args) if fn else f"ERROR: no tool named {name}"
            except (TypeError, ValueError) as e:
                out = f"ERROR: {e}"
        cut = len(out) > MAX_CHARS
        if cut:
            out = out[:MAX_CHARS] + f"\n[... cut: {len(out) - MAX_CHARS} more characters. Narrow the request (grep, a container, a metric).]"
        self.outputs.append(out)
        self.trace.append({"step": len(self.trace) + 1, "tool": name, "args": args, "chars": len(out),
                           "truncated": cut, "ms": round((time.time() - t0) * 1000), "output_head": out[:300]})
        return out

    # ---------------------------------------------------------------- read-only tools

    def t_list_sources(self) -> str:
        """Which environments this incident has evidence for, and what each holds."""
        lines = []
        for env in self.ev.envs:
            files = sorted(str(p.relative_to(self.ev.path(env))) for p in self.ev.path(env).rglob("*") if p.is_file())
            lines.append(f"{env}: " + ", ".join(files))
        return "\n".join(lines)

    def t_get_containers(self, env: str) -> str:
        """Every container on the host: state, health, restarts, exit code, OOM-killed."""
        d = self.ev.json(env, "containers.json") or {}
        rows = [f"captured_at {d.get('captured_at')}", "name | status | health | restarts | exit | oom_killed | started_at | finished_at"]
        for c in d.get("containers", []):
            rows.append(" | ".join(str(c.get(k)) for k in ("name", "status", "health", "restart_count", "exit_code", "oom_killed", "started_at", "finished_at")))
            if c.get("health") not in (None, "healthy") and c.get("last_health_output"):
                rows.append(f"    last health check output: {c['last_health_output'].strip()[:200]}")
        return "\n".join(rows)

    def t_get_logs(self, env: str, container: str, grep: str = "", tail: int = 60) -> str:
        """The last `tail` lines (max 200) of one container's log from the last 45 minutes, optionally only lines matching `grep` (case-insensitive regex)."""
        p = self.ev.path(env, "logs", f"{container}.log")
        if not p.exists():
            return f"no log for {container!r}. Containers with logs: {sorted(x.stem for x in self.ev.path(env, 'logs').glob('*.log'))}"
        lines = p.read_text(errors="replace").splitlines()
        if grep:
            rx = re.compile(grep, re.I)
            lines = [l for l in lines if rx.search(l)]
        tail = max(1, min(int(tail), 200))
        return f"{container}: {len(lines)} matching lines, last {min(tail, len(lines))}:\n" + "\n".join(lines[-tail:]) if lines else f"{container}: no matching lines"

    def t_get_events(self, env: str, container: str = "") -> str:
        """Docker events of the last 45 minutes (start, die, kill, oom, health_status), optionally for one container."""
        ev = self.ev.json(env, "events.json") or []
        if container:
            ev = [e for e in ev if e.get("container") == container]
        if not ev:
            return "no container events in the last 45 minutes" + (f" for {container}" if container else "")
        return "\n".join(f"{time.strftime('%H:%M:%S', time.gmtime(int(e['time'])))} {e['container']} {e['action']}"
                         + (f" exit={e['exit_code']}" if e.get("exit_code") else "") for e in ev[-60:])

    def t_get_host(self, env: str) -> str:
        """The host: disk use and biggest folders, memory and swap, load, top processes by memory, kernel OOM messages, docker disk use."""
        return json.dumps(self.ev.json(env, "host.json") or {}, indent=1)

    def t_get_metrics(self, env: str, metric: str = "") -> str:
        """CloudWatch, last 60 minutes at 1-minute points. Without `metric`: a summary of every metric (min, max, last). With it: all points."""
        m = self.ev.json(env, "metrics.json") or {}
        if metric:
            if metric not in m:
                return f"no metric {metric!r}; available: {sorted(m)}"
            return f"{metric}: " + ", ".join(f"{p['t']}={p['v']}" for p in m[metric]) or "no data points"
        out = []
        for k, pts in sorted(m.items()):
            v = [p["v"] for p in pts]
            out.append(f"{k}: {'no data' if not v else f'min {min(v)}, max {max(v)}, last {v[-1]} at {pts[-1][chr(116)]} ({len(v)} points)'}")
        return "\n".join(out)

    def t_get_bos_queues(self, env: str) -> str:
        """BOS's Brain event queue and failed events per workspace, as BOS's own alerter reads them."""
        d = self.ev.json(env, "bos.json")
        return json.dumps(d, indent=1) if d else "no BOS queue data for this environment (BOS runs on staging)"

    def t_get_preflight(self, env: str) -> str:
        """The output of BOS's own preflight checks, run when the evidence was captured."""
        p = self.ev.path(env, "preflight.txt")
        return p.read_text(errors="replace")[-3000:] if p.exists() else "no preflight output for this environment"

    def t_get_gateway(self, env: str) -> str:
        """The model gateway: readiness of each model, its request and rejection counters, llama.cpp health and slots, container CPU and memory."""
        d = self.ev.json(env, "gateway.json")
        return json.dumps(d, indent=1) if d else "no gateway data for this environment (the gateway runs on staging-model)"

    def t_get_changes(self, env: str) -> str:
        """What changed recently: the host's change log, config files' last-modified times, recent releases and approved infrastructure changes."""
        ch = self.ev.json(env, "changes.json") or {}
        dep = self.ev.json(env, "deploys.json") or {}
        return json.dumps({"host_change_log": ch.get("change_log", []), "config_last_modified": ch.get("config_modified", {}),
                           "releases": dep.get("releases", []), "infrastructure_changes": dep.get("infrastructure_changes", [])}, indent=1)

    def t_get_alarms(self) -> str:
        """CloudWatch alarms in ALARM state when the evidence was captured."""
        p = self.ev.dir / "alarms.json"
        a = json.loads(p.read_text()) if p.exists() else []
        return json.dumps(a, indent=1) if a else "no CloudWatch alarm in ALARM state"

    def t_list_runbooks(self) -> str:
        """The approved runbooks: the only fixes that can be proposed. Name, what it does, parameters, where it may run."""
        out = []
        for f in sorted((AGENTOPS / "runbooks").glob("*.yaml")):
            r = yaml.safe_load(f.read_text())
            out.append(f"{r['name']}: {r['description']}\n  params: {json.dumps(r['params'])}\n  environments: {r['environments']}")
        return "\n".join(out)

    # ---------------------------------------------------------------- the only "write": a proposal file

    def t_propose_fix(self, runbook: str, params: dict, reason: str) -> str:
        """Propose one approved runbook as the fix. Nothing runs: a person reviews, dry-runs and approves it separately."""
        from agentops.gate import runbooks as rb   # validation only: no executor is imported here
        problems = rb.validate(runbook, params)
        # A path for a runbook that changes files must come from the evidence, never from a guess.
        # (Round 1 proposed /var/log/salesops-debug.log for inc-04 although no tool had shown that name:
        # right by luck. agentops/results/FINDINGS.md.)
        if isinstance(params, dict) and isinstance(params.get("path"), str):
            seen = "\n".join(self.outputs)
            if params["path"] not in seen and params["path"] not in seen.replace("\\/", "/"):
                problems.append(f"path {params['path']!r} does not appear in any evidence you were shown: "
                                "name a file only after a tool has shown it")
        if problems:
            return "REFUSED: " + "; ".join(problems)
        self.proposal = {"runbook": runbook, "params": params, "reason": reason, "status": "proposed"}
        return f"proposal recorded: {runbook} {json.dumps(params)}. Nothing was run. A person must approve it with `make triage-approve`."
