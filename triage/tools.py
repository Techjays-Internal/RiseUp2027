"""Read-only evidence tools over one recorded incident.

The agent sees BOS only through these functions. They can read the alert, logs, metrics and deploy
history of the incident folder and nothing else: no shell, no network, no writes, and never truth.json.
Every item they return carries an evidence id (log:<service>:<line>, metric:<name>, deploy:<id>,
alert) that the agent must cite, and every id handed out is remembered so the scorer can check that
citations point at evidence the agent actually saw.

A live backend would implement the same five functions against Dozzle/docker logs, Prometheus and the
deploy log (D69); it is not built here.
"""
import json, pathlib, re

ALLOWED_FILES = {"alert.json", "metrics.json", "deploys.json"}   # plus logs/*.log; truth.json is never served
MAX_LINES = 40


class EvidenceStore:
    def __init__(self, incident_dir):
        self.dir = pathlib.Path(incident_dir).resolve()
        self.seen = set()            # evidence ids returned to the agent in this run

    def _read(self, name):
        if name not in ALLOWED_FILES:
            raise PermissionError(f"{name} is not readable by the agent")
        return json.loads((self.dir / name).read_text(encoding="utf-8"))

    def _log_path(self, service):
        if not re.fullmatch(r"[a-z0-9-]{1,40}", service or ""):
            raise ValueError("service must be a plain service name")
        p = (self.dir / "logs" / f"{service}.log").resolve()
        if p.parent != (self.dir / "logs").resolve() or not p.exists():
            raise FileNotFoundError(f"no logs for service '{service}'")
        return p

    # ---------------- tools ----------------
    def get_alert(self):
        self.seen.add("alert")
        return {"evidence_id": "alert", **self._read("alert.json")}

    def list_sources(self):
        logs = sorted(p.stem for p in (self.dir / "logs").glob("*.log"))
        return {"log_services": logs, "metrics": sorted(self._read("metrics.json")),
                "deploys": len(self._read("deploys.json"))}

    def read_logs(self, service, contains=None, limit=MAX_LINES):
        lines = self._log_path(service).read_text(encoding="utf-8").splitlines()
        hits = [(i + 1, l) for i, l in enumerate(lines) if not contains or contains.lower() in l.lower()]
        limit = max(1, min(int(limit or MAX_LINES), MAX_LINES))
        out = hits[-limit:]
        for n, _ in out:
            self.seen.add(f"log:{service}:{n}")
        return {"service": service, "total_matching": len(hits), "returned": len(out),
                "lines": [{"evidence_id": f"log:{service}:{n}", "text": l} for n, l in out]}

    def get_metric(self, name):
        m = self._read("metrics.json")
        if name not in m:
            raise KeyError(f"no metric '{name}'; call list_sources")
        pts = m[name]
        vals = [v for _, v in pts]
        # largest jump between consecutive points: where the series changed
        j = max(range(1, len(vals)), key=lambda i: abs(vals[i] - vals[i - 1]))
        self.seen.add(f"metric:{name}")
        return {"evidence_id": f"metric:{name}", "name": name, "window": [pts[0][0], pts[-1][0]], "step_minutes": 5,
                "first": vals[0], "last": vals[-1], "min": min(vals), "max": max(vals),
                "largest_change": {"at": pts[j][0], "from": vals[j - 1], "to": vals[j]},
                "points_every_15m": [pts[i] for i in range(0, len(pts), 3)] + ([pts[-1]] if (len(pts) - 1) % 3 else [])}

    def list_deploys(self):
        ds = self._read("deploys.json")
        for d in ds:
            self.seen.add(f"deploy:{d['id']}")
        return {"deploys": [{"evidence_id": f"deploy:{d['id']}", **d} for d in ds]}

    def exists(self, evidence_id):
        """For the scorer: does this id point at real evidence in the incident?"""
        if evidence_id == "alert":
            return True
        kind, _, rest = evidence_id.partition(":")
        try:
            if kind == "metric":
                return rest in self._read("metrics.json")
            if kind == "deploy":
                return any(d["id"] == rest for d in self._read("deploys.json"))
            if kind == "log":
                svc, _, n = rest.rpartition(":")
                return 1 <= int(n) <= len(self._log_path(svc).read_text(encoding="utf-8").splitlines())
        except Exception:
            return False
        return False


TOOL_SPECS = [
    {"name": "get_alert", "description": "The alert that started this incident.", "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "list_sources", "description": "Which services have logs, which metrics exist, how many deploys are recorded.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "read_logs", "description": f"Last log lines of one service (at most {MAX_LINES}), optionally only lines containing a substring (case-insensitive).",
     "parameters": {"type": "OBJECT", "properties": {"service": {"type": "STRING"}, "contains": {"type": "STRING"},
                                                     "limit": {"type": "INTEGER"}}, "required": ["service"]}},
    {"name": "get_metric", "description": "Summary of one metric over the 3 hours before the alert: first, last, min, max, largest change and points every 15 minutes.",
     "parameters": {"type": "OBJECT", "properties": {"name": {"type": "STRING"}}, "required": ["name"]}},
    {"name": "list_deploys", "description": "Recent changes: image deploys, config and secret changes, host and network changes, newest first.",
     "parameters": {"type": "OBJECT", "properties": {}}},
]
READ_ONLY_TOOLS = {s["name"] for s in TOOL_SPECS}
