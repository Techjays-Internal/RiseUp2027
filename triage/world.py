"""The investigation tools, implemented over one scenario's files.

These are plain Python functions with no model or framework code in them, so the raw
loop and any framework you try can share them. Each returns a short text block: the
model pays for every character on every later step (SubAPI resends the whole history).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNBOOKS = ROOT / "runbooks"
SCENARIOS = ROOT / "scenarios" / "data"
MAX_LOG_LINES = 20


def hhmm(iso: str) -> str:
    return iso[11:19]


class World:
    def __init__(self, scenario_dir: Path | str):
        self.dir = Path(scenario_dir)
        self.alert = json.loads((self.dir / "alert.json").read_text())
        self.logs = [json.loads(line) for line in (self.dir / "logs.jsonl").read_text().splitlines() if line]
        m = json.loads((self.dir / "metrics.json").read_text())
        self.metric_start, self.series = m["start"], m["series"]
        self.deploys = json.loads((self.dir / "deploys.json").read_text())

    # ---- tools ---------------------------------------------------------------------------
    def search_logs(self, query: str = "", service: str | None = None, level: str | None = None,
                    start: str | None = None, end: str | None = None) -> str:
        """Case-insensitive substring search. start/end are 'HH:MM' (UTC) on the incident day."""
        q = (query or "").lower()
        hits = [l for l in self.logs
                if (not q or q in l["msg"].lower())
                and (not service or l["service"] == service)
                and (not level or l["level"] == level.upper())
                and (not start or hhmm(l["ts"])[:5] >= start)
                and (not end or hhmm(l["ts"])[:5] <= end)]
        if not hits:
            services = sorted({l["service"] for l in self.logs})
            return f"0 matches. Services with logs: {', '.join(services)}."
        shown = hits[-MAX_LOG_LINES:]
        head = f"{len(hits)} matches, first at {hhmm(hits[0]['ts'])}, last at {hhmm(hits[-1]['ts'])}."
        if len(hits) > len(shown):
            head += f" Showing the last {len(shown)}; narrow the query or time range to see others."
        lines = [f"{hhmm(l['ts'])} {l['level']:<5} {l['service']}: {l['msg']}" for l in shown]
        return "\n".join([head, *lines])

    def get_metrics(self, service: str, metric: str | None = None) -> str:
        if service not in self.series:
            return f"Unknown service '{service}'. Services with metrics: {', '.join(self.series)}."
        metrics = self.series[service]
        if not metric:
            rows = [f"{name}: baseline {_avg(v[:30]):g}, now {_r(v[-1]):g}, max {_r(max(v)):g}" for name, v in metrics.items()]
            return f"{service} metrics (baseline = 09:00-09:30 average):\n" + "\n".join(rows)
        if metric not in metrics:
            return f"Unknown metric '{metric}' for {service}. Available: {', '.join(metrics)}."
        v = metrics[metric]
        buckets = [f"09:{i:02d} {_avg(v[i:i + 5]):g}" for i in range(0, len(v), 5)]
        return (f"{service} {metric}, 5-minute averages:\n" + ", ".join(buckets)
                + f"\nbaseline {_avg(v[:30]):g}, max {_r(max(v)):g} at 09:{v.index(max(v)):02d}, latest {_r(v[-1]):g}")

    def list_deploys(self, service: str | None = None) -> str:
        rows = [d for d in self.deploys if not service or d["service"] == service]
        if not rows:
            return "No deploys found."
        return "\n".join(f"{d['time']} {d['service']} {d['version']} [{d['type']}] {d['description']} "
                         f"(by {d['author']}; change: {d['change']})" for d in rows)

    def read_runbook(self, name: str | None = None) -> str:
        books = sorted(RUNBOOKS.glob("*.md"))
        if name:
            path = RUNBOOKS / f"{name.removesuffix('.md')}.md"
            if path.exists():
                return path.read_text()
        index = [f"{p.stem}: {p.read_text().splitlines()[1]}" for p in books]
        prefix = f"No runbook named '{name}'. " if name else ""
        return prefix + "Runbooks:\n" + "\n".join(index)


def _avg(values: list[float]) -> float:
    return _r(sum(values) / len(values))


def _r(x: float) -> float:
    """Round for display: 29997.9 -> 29998, 36.9553 -> 37.0, 0.22013 -> 0.22."""
    if abs(x) >= 100:
        return round(x)
    return round(x, 1) if abs(x) >= 1 else round(x, 3)


def scenario_ids() -> list[str]:
    return sorted(p.name for p in SCENARIOS.iterdir() if p.is_dir())
