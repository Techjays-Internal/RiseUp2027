"""Runs menu support: save one record per chat run, read its trace back, and compare it with the golden set.

A run record is small (question, window, settings, report, cost). The detailed events stay in the run's JSONL
trace, which already exists; the record only points at it by id. Everything here is read-only except `RunStore.save`,
which writes one JSON file per run under state/runs/ (or keeps it in memory when no directory is given).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_RUNS_DIR = ROOT / "state" / "runs"
DEFAULT_RESULTS_DIR = ROOT / "evals" / "results"
DEMO_LOGS = ROOT / "demo" / "sample_logs.parquet"
DEMO_KEY = ROOT / "demo" / "answer.json"
MIN_FULL_RUN = 25          # a "full" golden-set run: fewer cases than this is a subset or a smoke test
MAX_EVENTS = 2000          # a runaway trace must not make the detail page unusable
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
GUARD_EVENTS = ("budget_exceeded", "loop_detected", "context_compacted", "action_rejected", "report_rejected")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class RunStore:
    """One JSON file per run. `directory=None` keeps runs in memory only (tests, throwaway servers)."""

    def __init__(self, directory: pathlib.Path | str | None):
        self.dir = pathlib.Path(directory) if directory else None
        self._mem: dict[str, dict] = {}

    def save(self, record: dict) -> None:
        if not SAFE_ID.match(str(record.get("id", ""))):
            raise ValueError("unsafe run id")
        if self.dir is None:
            self._mem[record["id"]] = record
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / f".{record['id']}.tmp"
        tmp.write_text(json.dumps(record, default=str))
        tmp.replace(self.dir / f"{record['id']}.json")   # atomic: a reader never sees half a file

    def get(self, run_id: str) -> dict | None:
        if not SAFE_ID.match(run_id or ""):
            return None
        if self.dir is None:
            return self._mem.get(run_id)
        try:
            return json.loads((self.dir / f"{run_id}.json").read_text())
        except (OSError, ValueError):
            return None

    def _all(self) -> list[dict]:
        if self.dir is None:
            return list(self._mem.values())
        out = []
        for f in self.dir.glob("*.json") if self.dir.exists() else []:
            try:
                rec = json.loads(f.read_text())
            except (OSError, ValueError):
                continue                       # one corrupt file must not hide the others
            if isinstance(rec, dict) and rec.get("id"):
                out.append(rec)
        return out

    def list(self, limit: int = 200) -> list[dict]:
        """Newest first, light rows only (no report, no events)."""
        recs = sorted(self._all(), key=lambda r: r.get("started_at") or "", reverse=True)[:limit]
        return [summarise(r) for r in recs]

    # -- one run's trace -------------------------------------------------------------------------
    @staticmethod
    def read_trace(trace_dir: pathlib.Path | str, trace_id: str | None) -> list[dict] | None:
        """Events from the run's JSONL, or None when the file is gone. Corrupt lines are skipped."""
        if not trace_id or not SAFE_ID.match(trace_id):
            return None
        f = pathlib.Path(trace_dir) / f"{trace_id}.jsonl"
        try:
            text = f.read_text()
        except OSError:
            return None
        events = []
        for line in text.splitlines():
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if isinstance(ev, dict):
                events.append(ev)
            if len(events) >= MAX_EVENTS:
                break
        return events

    @staticmethod
    def guards(events: list[dict]) -> dict:
        """The guard events (what the harness did), and counts of the ordinary ones."""
        count = lambda t: sum(1 for e in events if e.get("type") == t)   # noqa: E731
        evs = [e for e in events if e.get("type") in GUARD_EVENTS]
        return {"events": evs,
                "counts": {"model_calls": count("model_call"), "tool_calls": count("tool_call"),
                           "retries": count("retry"), "errors": count("error"), "guard_events": len(evs)}}


def summarise(r: dict) -> dict:
    rep = r.get("report") or {}
    run = r.get("run") or {}
    return {"id": r["id"], "question": r.get("question"), "started_at": r.get("started_at"), "status": r.get("status"),
            "window": r.get("window"), "verdict": rep.get("verdict"), "incomplete": rep.get("incomplete"),
            "campaigns": len(rep.get("campaigns") or []), "steps": run.get("steps"), "tokens": run.get("tokens"),
            "cost_usd": run.get("cost_usd"), "seconds": run.get("seconds"), "engine": r.get("engine"),
            "model": r.get("model"), "stop_reason": r.get("stop_reason"), "error": r.get("error")}


# -- comparisons ---------------------------------------------------------------------------------------------

def golden_summary(results_dir: pathlib.Path | str) -> dict | None:
    """Averages from the latest full real-model golden-set run of each engine. None if there is none.

    Ignores subsets (fewer than 25 cases), the scripted fake model, and unreadable files, so the numbers a run is
    compared with are the ones recorded in DECISIONS, not a smoke test.
    """
    d = pathlib.Path(results_dir)
    if not d.exists():
        return None
    best: dict[str, tuple[str, dict]] = {}
    for f in sorted(d.glob("*.json")):
        try:
            data = json.loads(f.read_text())
            engine, rows = data["engine"], data["results"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if data.get("model") == "fake" or not isinstance(rows, list) or len(rows) < MIN_FULL_RUN:
            continue
        best[engine] = (f.name, data)        # files sort by timestamp, so the last one per engine wins
    if not best:
        return None
    out = {}
    for engine, (name, data) in best.items():
        rows = data["results"]
        def avg(k, rows=rows):
            return round(sum(float(r.get(k) or 0) for r in rows) / len(rows), 4)
        out[engine] = {"file": name, "model": data.get("model"), "cases": len(rows), "passed": data.get("passed"),
                       "avg_steps": round(avg("steps"), 2), "avg_cost_usd": avg("cost_usd"),
                       "avg_latency_s": round(avg("latency_s"), 1), "tags": data.get("tags") or {}}
    return out


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def score_demo(report: dict, window: dict, key: dict) -> dict:
    """Score a run on the demo log against demo/answer.json. Only campaigns that overlap the window count as expected."""
    w0, w1 = _dt(window["start"]), _dt(window["end"])
    inside = [c for c in key.get("campaigns", []) if _dt(c["first_seen"]) <= w1 and _dt(c["last_seen"]) >= w0]
    expected = sorted({ip for c in inside for ip in c["attacker_ips"]})
    known = {ip for c in key.get("campaigns", []) for ip in c["attacker_ips"]}
    found = {ip for c in (report.get("campaigns") or []) for ip in c.get("source_ips", [])}
    hit = [ip for ip in expected if ip in found]
    return {"expected": [c["label"] for c in inside], "expected_ips": expected, "found_ips": sorted(found),
            "recall": (len(hit) / len(expected)) if expected else None,
            "false_ips": sorted(found - known),
            "verdict_ok": (report.get("verdict") == "attack") == bool(inside),
            "note": "scored against demo/answer.json; campaigns overlapping the window count as expected"}


def is_demo(path: str | None) -> bool:
    try:
        return bool(path) and pathlib.Path(path).resolve() == DEMO_LOGS.resolve()
    except OSError:
        return False


# -- the harness, as configured -----------------------------------------------------------------------------

def harness_info(app) -> dict:
    """What guards and settings apply to a run. Read from the code's own constants so the page cannot drift."""
    from agent.budget import DEFAULT_MAX_COST_USD, DEFAULT_MAX_TOKENS, Budget
    from agent.context import DEFAULT_WINDOW_TOKENS, THRESHOLD
    from agent.engine import DEFAULT_MODEL
    from agent.loopguard import LOOP_LIMIT
    from agent.policy import MAX_TTL_HOURS, MIN_CONFIDENCE, Policy
    from agent.prompts import SYSTEM_PROMPT
    from agent.tools import MAX_RESULT_CHARS, ToolBox
    now = datetime.now(timezone.utc)
    tools = []
    for name, (desc, model, _fn) in ToolBox(None, now, now).registry.items():   # type: ignore[arg-type]
        props = model.model_json_schema().get("properties", {})
        tools.append({"name": name, "description": desc, "arguments": sorted(props)})
    b = Budget()
    policy = Policy.load()
    return {"engine": app.engine, "model": str(app.model or os.environ.get("SHERLOG_MODEL", DEFAULT_MODEL)),
            "max_steps": app.max_steps,
            "budget": {"max_cost_usd": b.max_cost, "max_tokens": b.max_tokens, "default_cost_usd": DEFAULT_MAX_COST_USD,
                       "default_tokens": DEFAULT_MAX_TOKENS, "checked": "before every model call"},
            "limits": {"result_chars": MAX_RESULT_CHARS, "field_chars": 512, "loop_limit": LOOP_LIMIT,
                       "compaction_fraction": THRESHOLD, "context_tokens": DEFAULT_WINDOW_TOKENS,
                       "query_timeout_s": 10, "max_rows_per_query": 50},
            "policy": {"min_confidence_blocks": MIN_CONFIDENCE, "max_ttl_hours": MAX_TTL_HOURS,
                       "allowlist": policy.entries, "unreadable": policy.unreadable},
            "tools": tools,
            "guards": ["Budget: steps, cost and tokens are checked before each model call",
                       "Loop stop: the third identical tool call is not executed",
                       "Compaction: old tool results become short stubs past 60% of the context window",
                       "Tool arguments are validated; unknown fields are refused",
                       "Tool results are capped and wrapped in <untrusted_log_data> tags",
                       "Report check: every cited request ID must exist in the logs",
                       "Action policy in code: blocks need one public, non-allowlisted IP at confidence 0.8 or more",
                       "Pending actions: a human approves or denies"],
            "approval": "Approving records a decision only. Nothing is applied: there is no firewall or WAF integration.",
            "system_prompt": SYSTEM_PROMPT}
