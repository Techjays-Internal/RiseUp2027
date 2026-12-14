"""Read-only evidence tools over ONE incident directory.

Design (see LEARNINGS.md): HolmesGPT models evidence gathering as declarative,
read-only "toolsets"; K8sGPT keeps the evidence layer deterministic and uses the
LLM only to explain. We do both: every tool is a pure read, returns stable
evidence IDs (log:<svc>:<line>, metric:<name>{labels}, deploy:<n>, alert), and a
hypothesis is only accepted if it cites IDs the agent actually retrieved.

Safety properties (each covered by tests/test_store.py):
  * the store is rooted at one incident directory; no path in a tool argument is
    ever used to open a file (services are matched against a fixed list), so path
    traversal is impossible;
  * the answer key lives outside incidents/ and is never reachable;
  * output size is capped per call; regex input is length-limited.
"""
import inspect
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

MAX_LOG_LINES = 40
MAX_PATTERN = 120
MAX_POINTS = 12


def _parse(ts):
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


class ToolError(Exception):
    pass


class IncidentStore:
    def __init__(self, incident_dir):
        self.dir = Path(incident_dir).resolve()
        self.alert = json.loads((self.dir / "alert.json").read_text())
        self.meta = json.loads((self.dir / "meta.json").read_text())
        self.metrics = json.loads((self.dir / "metrics.json").read_text())
        self.deploys = json.loads((self.dir / "deploys.json").read_text())
        self.logs = {}
        for f in sorted((self.dir / "logs").glob("*.log")):
            self.logs[f.stem] = f.read_text().splitlines()
        self.fired_at = _parse(self.alert["fired_at"])

    @property
    def id(self):
        return self.alert["id"]

    # ---- tools (all read-only) -------------------------------------------
    def get_alert(self):
        return {"evidence_id": "alert", **self.alert}

    def list_services(self):
        return {"services": {s: len(v) for s, v in self.logs.items()},
                "note": "values are number of retained log lines (a very low count may mean missing logs)"}

    def list_metrics(self):
        return {"metrics": sorted({self._mid(m) for m in self.metrics})}

    @staticmethod
    def _mid(m):
        lab = ",".join(f"{k}={v}" for k, v in sorted(m["labels"].items()))
        return f"metric:{m['name']}{{{lab}}}" if lab else f"metric:{m['name']}"

    def search_logs(self, service, query="", level="", limit=MAX_LOG_LINES):
        if service not in self.logs:
            raise ToolError(f"unknown service {service!r}; known: {sorted(self.logs)}")
        if len(query) > MAX_PATTERN:
            raise ToolError("query too long")
        limit = max(1, min(int(limit), MAX_LOG_LINES))
        try:
            rx = re.compile(query, re.I) if query else None
        except re.error as e:
            raise ToolError(f"bad regex: {e}")
        out = []
        for n, line in enumerate(self.logs[service], 1):
            if level and f" {level.upper()}" not in line[20:30]:
                continue
            if rx and not rx.search(line):
                continue
            out.append({"evidence_id": f"log:{service}:{n}", "line": line})
        total = len(out)
        # most recent lines are the most useful for triage
        return {"service": service, "matches": total, "returned": min(total, limit),
                "lines": out[-limit:],
                "note": "no matching lines" if total == 0 else ("truncated to most recent" if total > limit else "")}

    def get_metric(self, name, service="", caller="", model="", host="", mount=""):
        want = {k: v for k, v in dict(service=service, caller=caller, model=model, host=host, mount=mount).items() if v}
        hits = [m for m in self.metrics if m["name"] == name and all(m["labels"].get(k) == v for k, v in want.items())]
        if not hits:
            raise ToolError(f"no metric {name!r} with labels {want}; call list_metrics")
        res = []
        for m in hits[:4]:
            pts = m["points"]
            vals = [p[1] for p in pts]
            n = len(pts)
            idx = sorted({round(i * (n - 1) / (MAX_POINTS - 1)) for i in range(MAX_POINTS)})
            res.append({
                "evidence_id": self._mid(m), "labels": m["labels"], "unit": m["unit"],
                "window_minutes": self.meta["window_minutes"],
                "first": vals[0], "last": vals[-1], "min": min(vals), "max": max(vals),
                "mean_last_10pct": round(math.fsum(vals[-max(1, n // 10):]) / max(1, n // 10), 4),
                "mean_first_10pct": round(math.fsum(vals[:max(1, n // 10)]) / max(1, n // 10), 4),
                "samples": [[datetime.fromtimestamp(pts[i][0], tz=timezone.utc).strftime("%H:%M"), pts[i][1]] for i in idx],
            })
        return {"series": res}

    def recent_deploys(self, hours=24):
        hours = max(1, min(int(hours), 24 * 7))
        out = []
        for n, d in enumerate(self.deploys):
            age_h = (self.fired_at - _parse(d["ts"])).total_seconds() / 3600
            if 0 <= age_h <= hours:
                out.append({"evidence_id": f"deploy:{n}", "minutes_before_alert": round(age_h * 60), **d})
        return {"deploys": out, "note": "" if out else "no deploys in that window"}


TOOL_SPECS = {
    "get_alert": "Return the alert that fired. No arguments.",
    "list_services": "List services that have retained logs and how many lines each has. No arguments.",
    "list_metrics": "List available metric names (with labels). No arguments.",
    "search_logs": "args: service (required), query (regex, optional), level (INFO/WARN/ERROR/DEBUG, optional), limit (<=40). Returns most recent matches with evidence_ids.",
    "get_metric": "args: name (required), optional label filters service/caller/model/host/mount. Returns first/last/min/max and ~12 samples.",
    "recent_deploys": "args: hours (default 24). Returns deploys before the alert with evidence_ids.",
}


def call_tool(store, name, args):
    """Single dispatch point. Only names in TOOL_SPECS are callable (allow-list)."""
    if name not in TOOL_SPECS:
        raise ToolError(f"unknown or disallowed tool {name!r}; allowed: {sorted(TOOL_SPECS)}")
    if not isinstance(args, dict):
        raise ToolError("args must be an object")
    fn = getattr(store, name)
    # Argument errors are produced HERE, not by Python, so the text the model sees (and therefore the
    # cassette key of its next request) is identical on every Python version. The "unexpected keyword
    # argument" wording below is the one recorded in evidence/cassettes (Python 3.14 format).
    params = inspect.signature(fn).parameters
    for k in args:
        if k not in params:
            raise ToolError(f"bad arguments for {name}: IncidentStore.{name}() got an unexpected keyword argument '{k}'")
    missing = [p for p, v in params.items() if v.default is inspect.Parameter.empty and p not in args]
    if missing:
        raise ToolError(f"bad arguments for {name}: missing required argument(s): {', '.join(missing)}")
    try:
        return fn(**args)
    except (TypeError, ValueError) as e:
        raise ToolError(f"bad arguments for {name}: {type(e).__name__}")
