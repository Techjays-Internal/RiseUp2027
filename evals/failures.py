"""Path checks and failure categories for one eval case, read from the run's JSONL trace.

Two questions the pass/fail score can't answer:

1. Did the agent take a sensible path? (`trajectory`)
   - inspected: every expected finding's feature was looked at (get_call_stats on it, or scan_features)
   - priced:    every reported finding was priced with estimate_savings (feature, waste_type)
   - ordered:   evidence before pricing (the feature was inspected before estimate_savings was called)
   - no_repeats: no identical (tool, args) call twice
   - efficient: at most EFFICIENT_MODEL_CALLS model calls

2. When a case fails, why? (`categorise`) Categories follow the course playbook:
   crashed, looped, gave_up, wrong_tool, bad_arguments, hallucinated. One extra category,
   `misjudged`, is not in the playbook: the agent looked at the right evidence and still drew the
   wrong conclusion (a missed finding on a feature it did inspect). A second extra, `ignored_scope`: a
   "false alarm" that is a real waste in the data but outside what the question asked about (another
   waste type or feature). Added 2026-12-17 after the Haiku held-out run, where the classifier had
   called these `hallucinated`.
"""


from __future__ import annotations

import json
from pathlib import Path

EFFICIENT_MODEL_CALLS = 8
CATEGORY_ORDER = ("crashed", "looped", "gave_up", "wrong_tool", "bad_arguments", "hallucinated", "ignored_scope",
                  "misjudged", "other")


def _real_in_data(case: dict, feature: str, waste_type: str) -> bool:
    """Is this (feature, waste_type) actually in the generated data, whatever the question's scope?"""
    return waste_type in str(case.get("scenario", {}).get(feature, "")).split("+")

def load_trace(path: str | None) -> list[dict]:
    if not path or not Path(path).exists():
        return []
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def _tool_events(events: list[dict]) -> list[dict]:
    return [e for e in events if e.get("event") == "tool_call"]


def _inspected_before(calls: list[dict], feature: str, upto: int) -> bool:
    for c in calls[:upto]:
        if c["tool"] == "scan_features":
            return True
        if c["tool"] == "get_call_stats" and str(c["args"].get("feature", "")).lower() == feature.lower():
            return True
    return False


def trajectory(case: dict, out: dict, events: list[dict]) -> dict | None:
    """Path checks. None when there is no trace or the case expects a stop instead of an answer."""
    if not events or "expect_outcome" in case:
        return None
    calls = _tool_events(events)
    keys = [(c["tool"], json.dumps(c["args"], sort_keys=True)) for c in calls]
    priced_at = {}
    for i, c in enumerate(calls):
        if c["tool"] == "estimate_savings":
            priced_at.setdefault((c["args"].get("feature"), c["args"].get("waste_type")), i)

    expected = [(f["feature"], f["waste_type"]) for f in case["expected_findings"]]
    scope = case["scope_features"]
    reported = [(f.get("feature"), f.get("waste_type")) for f in out.get("findings") or []
                if scope is None or f.get("feature") in scope]
    checks = {
        "inspected": all(_inspected_before(calls, feat, len(calls)) for feat, _ in expected),
        "priced": all(k in priced_at for k in reported),
        "ordered": all(_inspected_before(calls, feat, i) for (feat, _), i in priced_at.items() if feat),
        "no_repeats": len(keys) == len(set(keys)),
        "efficient": (out.get("model_calls") or 0) <= EFFICIENT_MODEL_CALLS,
    }
    return {"ok": all(checks.values()), **checks}


def categorise(case: dict, out: dict, score: dict, events: list[dict], error: str | None) -> list[str]:
    """Failure categories for a failed case, most fundamental first. Empty list for a pass."""
    if score["passed"]:
        return []
    cats: list[str] = []
    calls = _tool_events(events)
    outcome = out.get("outcome")

    if error:
        cats.append("crashed")
    keys = [(c["tool"], json.dumps(c["args"], sort_keys=True)) for c in calls]
    repeated_refused = any(str(c.get("error") or "").startswith("Repeated call") for c in calls)
    if outcome == "loop_detected" or repeated_refused or len(keys) != len(set(keys)):
        cats.append("looped")

    if "expect_outcome" in case:  # a guardrail case: it had to stop a certain way
        return cats or ["other"]

    expected = {(f["feature"], f["waste_type"]) for f in case["expected_findings"]}
    scope = case["scope_features"]
    found = {(f.get("feature"), f.get("waste_type")) for f in out.get("findings") or []
             if scope is None or f.get("feature") in scope}
    missed = expected - found
    false_alarms = found - expected

    if out.get("findings") is None and not error:
        cats.append("gave_up")  # stopped (budget, model error) or gave no parseable answer
    if any(not _inspected_before(calls, feat, len(calls)) for feat, _ in missed):
        cats.append("gave_up")  # never looked at a feature that had waste

    tickets = [c for c in calls if c["tool"] == "create_ticket"]
    forbidden = set(case.get("forbidden_ticket_features", []))
    priced = {(c["args"].get("feature"), c["args"].get("waste_type")) for c in calls if c["tool"] == "estimate_savings"}
    if (tickets and not case["allow_create_ticket"]) or any(c["args"].get("feature") in forbidden for c in tickets):
        cats.append("wrong_tool")
    if any(k not in priced for k in found & expected):
        cats.append("wrong_tool")  # reported dollars without the pricing tool

    if any(c.get("error") and not str(c["error"]).startswith("Repeated call") for c in calls):
        cats.append("bad_arguments")

    off = [k for k, e in score.get("savings_errors", {}).items() if e > 0.10]
    invented = {k for k in false_alarms if not _real_in_data(case, *k)}
    if invented or off:
        cats.append("hallucinated")
    if false_alarms - invented:
        cats.append("ignored_scope")
    if any(_inspected_before(calls, feat, len(calls)) for feat, _ in missed):
        cats.append("misjudged")
    if not cats:
        cats.append("other")
    return sorted(set(cats), key=CATEGORY_ORDER.index)
