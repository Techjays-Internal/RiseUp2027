"""Local telemetry: one JSON line per run, plus feedback lines for each item the PM acts on.

Feedback is the most valuable signal. Every dismissed loop is a candidate new eval case,
and the acceptance rate tells you whether the ritual is earning its 15 minutes.
Stored locally in telemetry/runs.jsonl (git-ignored). Nothing leaves the machine.
"""
import json
import time
import uuid
from collections import Counter
from pathlib import Path

LOG_PATH = Path(__file__).resolve().parent.parent / "telemetry" / "runs.jsonl"


def new_run_id():
    return uuid.uuid4().hex[:12]


def _append(record, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), **record}) + "\n")


def log_run(record, path=LOG_PATH):
    _append({"type": "run", **record}, path)


def log_feedback(run_id, item, verdict, reason="", path=LOG_PATH):
    _append({"type": "feedback", "run_id": run_id, "item": item,
             "verdict": verdict, "reason": reason}, path)


def summarize(path=LOG_PATH):
    """Counts per ritual and per feedback verdict. Use this to decide what to fix next."""
    if not path.exists():
        return {"runs": 0}
    runs, verdicts, reasons, latencies = Counter(), Counter(), Counter(), []
    for line in path.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if rec["type"] == "run":
            runs[rec["ritual"]] += 1
            latencies.append(rec.get("latency_ms", 0))
        elif rec["type"] == "feedback":
            verdicts[rec["verdict"]] += 1
            if rec["verdict"] == "dismissed" and rec.get("reason"):
                reasons[rec["reason"]] += 1
    total = sum(verdicts.values())
    return {
        "runs_by_ritual": dict(runs),
        "feedback": dict(verdicts),
        "acceptance_rate": round(verdicts["accepted"] / total, 2) if total else None,
        "top_dismiss_reasons": reasons.most_common(5),
        "median_latency_ms": sorted(latencies)[len(latencies) // 2] if latencies else None,
    }
