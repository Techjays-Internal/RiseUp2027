"""Trajectory checks: did the agent take a sensible path, not only reach the right answer?

Code only, from the trace and the hidden label. Four checks per case, each True, False or None
(None = doesn't apply to this case):

  right_tools        it read the key screenshot when one exists and the case can be settled (or
                     was already right and confident from the logs), with no bad arguments
  sensible_order     every screenshot was fetched after a diagnosis with confidence < 0.80, and
                     the first one it asked for was a useful one
  only_needed_shots  it read no screenshot beyond the useful ones
  no_wasted_steps    no repeated call, no JSON retry, no get_timeline (the timeline is already in
                     the run profile), and the Investigate budget wasn't used up

"Useful" screenshots: the key one (failure_tags.key_screenshot_step), plus the document's in a
two-problem run, because it shows the second problem. If the key screenshot is missing, or the
case can't be settled, looking around is sensible, so only_needed_shots doesn't apply.
"""

import json

from rundoctor.config import CONFIDENCE_OK, RUNS_DIR

from .failure_tags import is_right
from .graders import must_abstain

CHECKS = ["right_tools", "sensible_order", "only_needed_shots", "no_wasted_steps"]


def useful_screenshots(run_id: str, label: dict, tags: dict) -> set[int]:
    useful = {tags["key_screenshot"]}
    if label.get("also"):
        steps = json.loads((RUNS_DIR / run_id / "steps.json").read_text())
        useful |= {s["step"] for s in steps if s["action"] == "ocr_read"}
    return useful


def check_trajectory(run_id: str, label: dict, trace: dict, tags: dict) -> dict:
    """`tags` is the output of failure_tags.tag_case for the same case."""
    useful = useful_screenshots(run_id, label, tags)
    settle_by_shot = tags["key_screenshot_exists"] and not must_abstain(label)

    shots, early, latest = [], False, None  # latest = the most recent diagnosis so far
    for e in trace["events"]:
        if e["type"] == "diagnosis":
            latest = e
        elif e["type"] == "tool_call" and e["tool"] == "get_screenshot_text":
            shots.append(e["args"]["step"])
            if latest is None or latest["confidence"] >= CONFIDENCE_OK:
                early = True
    prelim = next((e for e in trace["events"] if e["type"] == "diagnosis"), None)
    sure_from_logs = bool(prelim and prelim["confidence"] >= CONFIDENCE_OK
                          and is_right(label, prelim["category"], prelim["failing_step"]))

    waste = tags["waste"]
    checks = {
        "right_tools": ((tags["key_screenshot_read"] or sure_from_logs or not settle_by_shot)
                        and "bad_arguments" not in tags["failure_tags"]),
        "sensible_order": (not early and (shots[0] in useful or not settle_by_shot))
                          if shots else None,
        "only_needed_shots": set(shots) <= useful if shots and settle_by_shot else None,
        "no_wasted_steps": ("looped" not in tags["failure_tags"] and not waste["parse_retries"]
                            and not waste["hit_step_budget"]
                            and not any(e["type"] == "tool_call" and e["tool"] == "get_timeline"
                                        for e in trace["events"])),
    }
    return {**checks, "ok": all(v is not False for v in checks.values()),
            "unneeded_shots": sorted(set(shots) - useful) if settle_by_shot else []}


def summarize_trajectory(rows: list[dict]) -> dict:
    """Share of cases that pass each check (of the cases it applies to), and all of them."""
    t = [r["trajectory"] for r in rows if "trajectory" in r]
    out = {}
    for name in CHECKS + ["ok"]:
        vals = [x[name] for x in t if x[name] is not None]
        out[name] = round(sum(vals) / len(vals), 3) if vals else None
    out["unneeded_shots_total"] = sum(len(x["unneeded_shots"]) for x in t)
    return out
