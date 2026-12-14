"""Trajectory checks: did the agent investigate in a sensible order? Read from a run's JSONL trace, offline.

    python -m evals.trajectory evals/results/<file>.json

Four checks (EVALS.md): log_stats before any drill-down, an encoded payload not classified without a decoding step, no
identical tool call repeated, and the run inside its budget. These grade the path, not the answer: a run can be right and
still have a bad path, and the weakened-agent check (disabled tools, small step cap) should move these numbers.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DRILL = {"query_logs", "decode_payload"}
DECODERS = {"decode_payload", "match_signatures"}          # match_signatures decodes up to three layers before matching
CHECKS = ("log_stats_first", "decoded_before_classifying", "no_repeated_calls", "within_budget")
MAX_STEPS = 25
_PCT = re.compile(r"(?:%[0-9a-fA-F]{2}.*){3,}")             # three or more %xx escapes in one field
# base64 as a parameter value: after "=", 24+ base64 characters with an upper-case letter, a lower-case letter and a digit.
# Ordinary long paths and slugs (letters, dashes, slashes) do not match.
_B64 = re.compile(r"(?<==)(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[a-z])(?=[A-Za-z0-9+/]*\d)[A-Za-z0-9+/]{24,}={0,2}")


def has_encoded_payload(rows: list[dict]) -> bool:
    """True if a cited request carries percent-encoded or base64 text a classifier would need to decode."""
    return any(_PCT.search(str(r.get(k) or "")) or _B64.search(str(r.get(k) or "")) for r in rows for k in ("path", "body"))


def check_trajectory(events: list[dict], *, encoded: bool = False, max_steps: int = MAX_STEPS) -> dict[str, bool]:
    calls = [e for e in events if e.get("type") == "tool_call"]
    end = next((e for e in reversed(events) if e.get("type") == "run_end"), {})

    def at(pred):
        return next((i for i, c in enumerate(calls) if pred(c)), None)

    def when(i):                       # the step the call was made in; the position in the trace if the trace has no steps
        return calls[i].get("step", i)

    stats, drill = at(lambda c: c["tool"] == "log_stats"), at(lambda c: c["tool"] in DRILL)
    log_stats_first = stats is not None and (drill is None or when(stats) <= when(drill))   # same step counts as together
    seen, repeated = set(), False
    for c in calls:
        key = (c["tool"], json.dumps(c.get("arguments"), sort_keys=True) if not isinstance(c.get("arguments"), str) else c["arguments"])
        repeated |= key in seen
        seen.add(key)
    repeated |= any(e.get("type") == "loop_detected" for e in events)
    decoded = (not encoded) or any(c["tool"] in DECODERS for c in calls)
    in_budget = (end.get("stop_reason") == "submitted" and int(end.get("steps") or 0) <= max_steps
                 and not any(e.get("type") == "budget_exceeded" for e in events))
    return {"log_stats_first": bool(log_stats_first), "decoded_before_classifying": bool(decoded),
            "no_repeated_calls": not repeated, "within_budget": bool(in_budget)}


def summarise(rows: list[dict]) -> dict:
    """Share of runs passing each check, and passing all four. Rows without a trajectory are ignored."""
    t = [r["trajectory"] for r in rows if r.get("trajectory")]
    out = {c: round(sum(x[c] for x in t) / len(t), 3) for c in CHECKS} if t else {c: None for c in CHECKS}
    out["all_checks_share"] = round(sum(all(x[c] for c in CHECKS) for x in t) / len(t), 3) if t else None
    out["runs"] = len(t)
    return out


def annotate(results: dict, root: pathlib.Path = ROOT) -> list[dict]:
    """Add a `trajectory` entry to every case row of a result file (reads each trace and the cited request rows)."""
    from agent.store import LogStore
    from evals.judge import evidence_rows
    from evals.run_evals import load_events
    rows = []
    for r in results["results"]:
        if not r.get("trace"):
            rows.append(r)
            continue
        events = load_events(root / r["trace"])
        enc = False
        if r.get("report"):
            store = LogStore.from_parquet(root / "evals" / "cases" / results["split"] / r["case"] / "window.parquet")
            enc = has_encoded_payload(evidence_rows(store, r["report"]))
        rows.append({**r, "trajectory": check_trajectory(events, encoded=enc, max_steps=int(next((e.get("max_steps") for e in events if e.get("type") == "run_start"), MAX_STEPS)))})
    return rows


if __name__ == "__main__":
    data = json.loads(pathlib.Path(sys.argv[1]).read_text())
    rows = annotate(data)
    print(json.dumps(summarise(rows), indent=1))
    for r in rows:
        if r.get("trajectory") and not all(r["trajectory"].values()):
            print(" ", r["case"], [k for k, v in r["trajectory"].items() if not v])
