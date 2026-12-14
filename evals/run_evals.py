"""Eval runner. Run from the pm-ritual folder:

  python3 -m evals.run_evals           # rules baseline, no key needed
  python3 -m evals.run_evals --llm     # LLM layer, needs ANTHROPIC_API_KEY

Metrics, per fixture:
  morning_recall      expected open loops found / expected (baseline-scoreable items only in baseline mode)
  morning_precision   found loops that match an expected loop / found loops
  citation_validity   found loops whose evidence is a real substring of that meeting's notes
  must_not_close      tagged actions that a later note closes must NOT appear as open
  friday_top3         overlap of the top 3 priorities with the expected top 3

Exits non-zero if any threshold fails, so it can gate a prompt change in CI.
"""
import argparse
import json
import sys
from pathlib import Path

from ritual import cli

FIXTURES = Path(__file__).parent / "fixtures"
THRESHOLDS = {
    "morning_recall": 0.8,
    "morning_precision": 0.8,
    "citation_validity": 1.0,
    "must_not_close": 1.0,
    "friday_top3": 0.67,
}


def _norm(s):
    return " ".join(s.split()).lower()


def _matches(expected, loop):
    if "id" in expected:
        return loop.get("action_id") == expected["id"]
    return (loop.get("source_meeting") == expected["source_meeting"]
            and expected["contains"].lower() in loop.get("text", "").lower())


def score_morning(case, out, data, mode):
    expected = case["expected"]["open_loops"]
    found = out.get("open_loops", [])
    scoreable = [e for e in expected if mode == "llm" or e.get("baseline", True)]

    recall = (sum(any(_matches(e, l) for l in found) for e in scoreable) / len(scoreable)) if scoreable else 1.0
    # No loops reported means no false positives, so precision is 1.0. Misses show up in recall.
    precision = (sum(any(_matches(e, l) for e in expected) for l in found) / len(found)) if found else 1.0

    notes_by_meeting = {m["id"]: _norm(m.get("notes") or "") for m in data["meetings"]}
    valid = [l for l in found if _norm(l.get("evidence", "")) and
             _norm(l["evidence"]) in notes_by_meeting.get(l.get("source_meeting"), "")]
    citation = len(valid) / len(found) if found else 1.0

    closed_ids = set(case["expected"].get("must_not_close", []))
    leaked = [l for l in found if l.get("action_id") in closed_ids]
    not_closed = 1.0 if not leaked else 0.0

    return {
        "morning_recall": recall,
        "morning_precision": precision,
        "citation_validity": citation,
        "must_not_close": not_closed,
    }


def score_friday(case, out):
    expected = set(case["expected"]["top3"])
    got = [p["id"] for p in out.get("priorities", [])][:3]
    return {"friday_top3": len(expected & set(got)) / len(expected), "_got": got}


def evaluate(llm=False):
    """Run every fixture and return structured results. Used by the CLI and the web tester."""
    mode = "llm" if llm else "baseline"
    per_case, failures = {}, []
    for path in sorted(FIXTURES.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        data = case["input"]
        try:
            out, _ = cli.run(case["ritual"], data, use_llm=llm)
        except Exception as exc:  # a crash is a failed case, not a stopped run
            failures.append(f"{path.name}: {exc}")
            continue
        try:
            if case["ritual"] == "morning":
                scores = score_morning(case, out, data, mode)
            else:
                scores = score_friday(case, out)
        except (KeyError, TypeError) as exc:
            failures.append(f"{path.name}: expected block incomplete ({exc})")
            continue
        per_case[path.name] = {k: round(v, 2) for k, v in scores.items() if not k.startswith("_")}

    agg = {}
    for scores in per_case.values():
        for k, v in scores.items():
            agg.setdefault(k, []).append(v)
    summary = {}
    for metric, values in agg.items():
        avg = round(sum(values) / len(values), 2)
        summary[metric] = {"value": avg, "threshold": THRESHOLDS[metric], "pass": avg >= THRESHOLDS[metric]}
        if not summary[metric]["pass"]:
            failures.append(f"{metric}={avg:.2f} < {THRESHOLDS[metric]}")
    return {"mode": mode, "cases": per_case, "summary": summary, "errors": failures}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--llm", action="store_true")
    a = p.parse_args(argv)
    result = evaluate(llm=a.llm)
    print(f"mode={result['mode']}")
    for name, scores in result["cases"].items():
        print(f"  {name}: {scores}")
    print("aggregate:")
    for metric, row in result["summary"].items():
        print(f"  {metric:18} {row['value']:.2f}  (threshold {row['threshold']})  {'PASS' if row['pass'] else 'FAIL'}")
    for f in result["errors"]:
        print("ERROR:", f)
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
