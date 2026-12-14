"""The investigation tools, implemented over one scenario's files.

These are plain Python functions with no model or framework code in them, so the raw
loop and any framework you try can share them. Each returns a short text block: the
model pays for every character on every later step (SubAPI resends the whole history).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNBOOKS = ROOT / "runbooks"
SCENARIOS = ROOT / "scenarios" / "data"
MAX_LOG_LINES = 20


def hhmm(iso: str) -> str:
    return iso[11:19]


LOG_FIELDS = ("ts", "level", "service", "msg")


class World:
    """One scenario's files. Loading never raises on bad data: unreadable files and malformed log
    lines are skipped and listed in `problems`, and the tools mention them in their results."""

    def __init__(self, scenario_dir: Path | str):
        self.dir = Path(scenario_dir)
        self.problems: list[str] = []
        alert = self._read_json("alert.json", {})
        self.alert = alert if isinstance(alert, dict) and alert else {"title": "unknown alert (alert.json unreadable)"}
        self.logs = self._read_logs()
        m = self._read_json("metrics.json", {})
        series = m.get("series") if isinstance(m, dict) else None
        self.metric_start = m.get("start") if isinstance(m, dict) else None
        self.series = {svc: {k: v for k, v in metrics.items() if _numbers(v)}
                       for svc, metrics in (series or {}).items() if isinstance(metrics, dict)}
        if series is None:
            self.problems.append("metrics.json has no 'series'")
        deploys = self._read_json("deploys.json", [])
        self.deploys = [d for d in deploys if isinstance(d, dict)] if isinstance(deploys, list) else []

    def _read_json(self, name: str, default):
        try:
            return json.loads((self.dir / name).read_text())
        except FileNotFoundError:
            self.problems.append(f"{name} is missing")
        except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
            self.problems.append(f"{name} is unreadable ({type(e).__name__})")
        return default

    def _read_logs(self) -> list[dict]:
        try:
            text = (self.dir / "logs.jsonl").read_text()
        except FileNotFoundError:
            self.problems.append("logs.jsonl is missing")
            return []
        except (UnicodeDecodeError, OSError) as e:
            self.problems.append(f"logs.jsonl is unreadable ({type(e).__name__})")
            return []
        logs, bad = [], 0
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            if isinstance(entry, dict) and all(isinstance(entry.get(k), str) for k in LOG_FIELDS):
                logs.append(entry)
            else:
                bad += 1
        if bad:
            self.problems.append(f"{bad} malformed log line(s) skipped")
        return logs

    def _note(self, topic: str) -> str:
        """A short data-quality note for results, when this scenario's files had problems."""
        hits = [p for p in self.problems if topic in p]
        return f" (Data note: {'; '.join(hits)}.)" if hits else ""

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
            if not self.logs:
                return "0 matches: no log lines are available for this incident." + self._note("log")
            services = sorted({l["service"] for l in self.logs})
            return (f"0 matches. Services with logs: {', '.join(services)}. Try a shorter query, another "
                    "service or a wider time range." + self._note("log"))
        groups: dict[tuple, list[dict]] = {}
        for l in hits:  # collapse lines that differ only in numbers and ids
            groups.setdefault((l["level"], l["service"], shape(l["msg"])), []).append(l)
        ordered = sorted(groups.values(), key=lambda g: g[-1]["ts"])
        shown = ordered[-MAX_LOG_LINES:]
        head = f"{len(hits)} matches, first at {hhmm(hits[0]['ts'])}, last at {hhmm(hits[-1]['ts'])}."
        if len(ordered) < len(hits):
            head += f" {len(ordered)} distinct lines; repeats collapsed with a count."
        if len(ordered) > len(shown):
            head += f" Showing the last {len(shown)}; narrow the query or time range to see others."
        return "\n".join([head + self._note("log"), *(_line(g) for g in shown)])

    def search_past_incidents(self, query: str) -> str:
        from .memory import search  # local import: memory reads every scenario folder
        return search(query, exclude=self.dir)

    def get_metrics(self, service: str, metric: str | None = None) -> str:
        if not self.series:
            return "No metrics are available for this incident." + self._note("metrics")
        if service not in self.series:
            return f"Unknown service '{service}'. Services with metrics: {', '.join(self.series)}."
        if not self.series[service]:
            return f"No usable metrics for {service}." + self._note("metrics")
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
        rows = [d for d in self.deploys if not service or d.get("service") == service]
        if not rows:
            scope = f" for {service}" if service else ""
            return f"No deploys found{scope}." + self._note("deploys")
        return "\n".join(f"{d.get('time', '?')} {d.get('service', '?')} {d.get('version', '?')} [{d.get('type', '?')}] "
                         f"{d.get('description', '')} (by {d.get('author', '?')}; change: {d.get('change', '?')})"
                         for d in rows)

    def read_runbook(self, name: str | None = None) -> str:
        books = sorted(RUNBOOKS.glob("*.md"))
        if name:
            path = RUNBOOKS / f"{name.removesuffix('.md')}.md"
            if path.exists():
                return path.read_text()
        index = [f"{p.stem}: {_summary_line(p)}" for p in books]
        prefix = f"No runbook named '{name}'. " if name else ""
        return prefix + "Runbooks:\n" + "\n".join(index)


def _summary_line(path: Path) -> str:
    """Line 2 of a runbook is its one-line summary; fall back to the first non-empty line."""
    lines = [l for l in path.read_text().splitlines() if l.strip()]
    full = path.read_text().splitlines()
    return full[1] if len(full) > 1 and full[1].strip() else (lines[0] if lines else "(empty)")


def _numbers(v) -> bool:
    return isinstance(v, list) and bool(v) and all(isinstance(x, (int, float)) for x in v)


def shape(msg: str) -> str:
    """A message with its numbers and ids blanked, so repeats of one event group together."""
    return re.sub(r"[0-9a-f]*\d[0-9a-f]*", "#", msg.lower())


def _line(group: list[dict]) -> str:
    first, last = group[0], group[-1]
    text = f"{hhmm(first['ts'])} {first['level']:<5} {first['service']}: {first['msg']}"
    if len(group) > 1:
        text += f"  [x{len(group)} similar, {hhmm(first['ts'])[:5]}-{hhmm(last['ts'])[:5]}]"
    return text


def _avg(values: list[float]) -> float:
    return _r(sum(values) / len(values))


def _r(x: float) -> float:
    """Round for display: 29997.9 -> 29998, 36.9553 -> 37.0, 0.22013 -> 0.22."""
    if abs(x) >= 100:
        return round(x)
    return round(x, 1) if abs(x) >= 1 else round(x, 3)


def scenario_ids() -> list[str]:
    return sorted(p.name for p in SCENARIOS.iterdir() if p.is_dir())
