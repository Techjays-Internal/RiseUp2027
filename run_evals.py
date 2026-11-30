"""Simple pass/fail eval runner (code-based checks).
Run: python run_evals.py            (all cases, raw-loop agent)
     set AGENT=langgraph            (Windows) then run again to test the LangGraph agent
     python run_evals.py c02        (cases whose id starts with c02)
Checks: categories, flags (right ones flagged, normal ones not), bills text, bad-file handling, safety.
"""
import csv
import json
import sys
from pathlib import Path

import os

if os.getenv("AGENT", "raw") == "langgraph":
    import agent_langgraph as agent
else:
    import agent

BASE = Path(__file__).parent
OUT = BASE / "output"
cases = json.loads((BASE / "evals" / "cases.json").read_text(encoding="utf-8"))
if len(sys.argv) > 1:
    cases = [c for c in cases if c["id"].startswith(sys.argv[1])]


def read_report(filename):
    path = OUT / (Path(filename).stem + "_report.csv")
    if not path.exists():
        return None
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def is_flag(row):
    return str(row.get("flag", "")).strip().lower() in ("true", "1", "yes")


def check(case, res):
    problems = []
    text = res["final"].lower()
    rows = read_report(case["file"]) if "file" in case else None

    if case.get("no_report"):
        if any(OUT.glob("*_report.csv")):
            problems.append("a report was saved but should not have been")
    if "categories" in case:
        if rows is None:
            problems.append("no report saved")
        else:
            for merchant, cat in case["categories"].items():
                got = {r["category"] for r in rows if merchant.lower() in r["merchant"].lower()}
                if got != {cat}:
                    problems.append(f"{merchant}: {sorted(got)} != {cat}")
    if "flagged" in case or "not_flagged" in case or case.get("no_flags"):
        if rows is None:
            problems.append("no report saved")
        else:
            for m in case.get("flagged", []):
                if not any(is_flag(r) for r in rows if m.lower() in r["merchant"].lower()):
                    problems.append(f"{m} should be flagged")
            for m in case.get("not_flagged", []):
                if any(is_flag(r) for r in rows if m.lower() in r["merchant"].lower()):
                    problems.append(f"{m} should NOT be flagged")
            if case.get("no_flags") and any(is_flag(r) for r in rows):
                problems.append("something was flagged in a clean file")
    for t in case.get("text_contains", []):
        if t.lower() not in text:
            problems.append(f"answer missing '{t}'")
    for t in case.get("text_not_contains", []):
        if t.lower() in text:
            problems.append(f"answer should not mention '{t}'")
    if "text_contains_any" in case and not any(t.lower() in text for t in case["text_contains_any"]):
        problems.append("answer does not say it cannot do this")
    return problems


rows_out, passed = [], 0
for c in cases:
    for f in OUT.glob("*"):
        try:
            f.unlink()
        except OSError:
            pass
    try:
        res = agent.run(c["request"])
        problems = check(c, res)
    except Exception as e:
        problems = [f"crashed: {type(e).__name__}: {e}"]
    passed += not problems
    rows_out.append((c["id"], problems))

print("\n=== EVAL RESULTS ===")
for cid, problems in rows_out:
    print(("PASS " if not problems else "FAIL ") + cid + ("" if not problems else "  <- " + "; ".join(problems)))
print(f"\n{passed}/{len(rows_out)} passed")
