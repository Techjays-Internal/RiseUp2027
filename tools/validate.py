#!/usr/bin/env python3
"""Feedback sensor 1: check the agent's extracted JSON against the schemas.

Checks plan.json, signals.json, asks.json and roi.json in a run folder: shape, ids, the details each
signal type must carry, and that every ticket named exists in tickets.csv.

Usage
  python tools/validate.py runs/run-01

Prints one line per problem. Exit code 0 when everything passes, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

from sources import ROOT, tickets

NAMES = ("plan", "signals", "asks", "roi")
SCHEMAS = {n: json.loads((ROOT / "schemas" / f"{n}.schema.json").read_text(encoding="utf-8")) for n in NAMES}

# details each signal type must carry for the compute step to size it
REQUIRED_DETAILS = {
    "dependency_late": ["due_date", "due_src", "received", "needs_working_days", "needs_src"],
    "third_party_cutoff": ["cutoff_date", "cutoff_src", "ticket"],
    "key_person": ["person", "from", "to", "src"],
    "sponsor_engagement": ["person"],
}


def check_file(name: str, path: Path) -> list[str]:
    if not path.exists():
        return [f"{name}.json: missing"]
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{name}.json: not valid JSON ({exc})"]
    problems = []
    for err in sorted(Draft202012Validator(SCHEMAS[name]).iter_errors(obj), key=lambda e: list(map(str, e.path))):
        where = "/".join(str(p) for p in err.path) or "(top)"
        message = err.message if len(err.message) < 220 else err.message[:220] + "..."
        problems.append(f"{name}.json: {where}: {message}")
    if problems or not isinstance(obj, dict):
        return problems
    known = tickets()
    if name == "plan":
        ids = [m["id"] for m in obj["milestones"]]
        for need in ("M3", "M4", "M5"):
            if need not in ids:
                problems.append(f"plan.json: milestones: {need} is missing")
        m4 = next((m for m in obj["milestones"] if m["id"] == "M4"), None)
        if m4 and not m4.get("end_date"):
            problems.append("plan.json: milestones: M4 (user acceptance testing) needs its end_date")
    if name == "signals":
        seen = set()
        for i, s in enumerate(obj["signals"]):
            if s["id"] in seen:
                problems.append(f"signals.json: signals/{i}: duplicate id {s['id']}")
            seen.add(s["id"])
            for field in REQUIRED_DETAILS.get(s["type"], []):
                if s["details"].get(field) in (None, "", []):
                    problems.append(f"signals.json: signals/{i} ({s['type']}): details.{field} is required")
            t = s["details"].get("ticket")
            if t and t not in known:
                problems.append(f"signals.json: signals/{i}: ticket {t} is not in tickets.csv")
    if name == "asks":
        seen = set()
        for i, a in enumerate(obj["asks"]):
            if a["id"] in seen:
                problems.append(f"asks.json: asks/{i}: duplicate id {a['id']}")
            seen.add(a["id"])
            if a["ticket"] and a["ticket"] not in known:
                problems.append(f"asks.json: asks/{i}: ticket {a['ticket']} is not in tickets.csv")
            if a["response"] != "pending" and not (a["response_quote"] and a["response_src"]):
                problems.append(f"asks.json: asks/{i}: an accepted or declined ask needs response_quote and response_src")
    if name == "roi":
        seen = set()
        for i, c in enumerate(obj["claims"]):
            if c["id"] in seen:
                problems.append(f"roi.json: claims/{i}: duplicate id {c['id']}")
            seen.add(c["id"])
            if c["src"].startswith("D:") and c["value"] is not None:
                problems.append(f"roi.json: claims/{i}: a claim measured from a data file leaves value null; the code measures it")
            if not c["src"].startswith("D:") and not c["quote"]:
                problems.append(f"roi.json: claims/{i}: quote the words the claim comes from")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="run folder holding plan.json, signals.json, asks.json and roi.json")
    args = ap.parse_args()
    run = Path(args.run)
    problems = []
    for name in NAMES:
        problems += check_file(name, run / f"{name}.json")
    if problems:
        print(f"SCHEMA CHECK FAILED: {len(problems)} problem(s)")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("SCHEMA CHECK PASSED: plan, signals, asks, roi")
    return 0


if __name__ == "__main__":
    sys.exit(main())
