"""Week 1 eval runner: simple pass/fail on the golden set.

A case passes when the agent's category AND failing step match the hidden label.
Labels are read here only; the agent never sees them.

Usage:
  python -m evals.run_evals                       # whole golden set
  python -m evals.run_evals --runs RUN-0001 RUN-0007
  python -m evals.run_evals --workers 3           # run cases in parallel
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from rundoctor.agent import AgentError, diagnose_run
from rundoctor.config import LABELS_DIR, ROOT

GOLDEN = Path(__file__).parent / "golden_set.json"
RESULTS_DIR = Path(__file__).parent / "results"


def run_case(run_id: str) -> dict:
    label = json.loads((LABELS_DIR / f"{run_id}.json").read_text())
    row = {"run_id": run_id, "expected_category": label["category"],
           "expected_step": label["failing_step"]}
    try:
        diagnosis, trace_path = diagnose_run(run_id)
    except AgentError as e:
        return {**row, "passed": False, "error": str(e)}
    trace = json.loads(trace_path.read_text())
    d = diagnosis.model_dump()
    category_ok = d["category"] == label["category"]
    step_ok = d["failing_step"] == label["failing_step"]
    return {
        **row,
        "category": d["category"], "failing_step": d["failing_step"],
        "category_ok": category_ok, "step_ok": step_ok, "passed": category_ok and step_ok,
        "stage": d["stage"], "confidence": d["confidence"],
        "screenshots_fetched": [e["args"]["step"] for e in trace["events"]
                                if e["type"] == "tool_call" and e["tool"] == "get_screenshot_text"],
        "llm_calls": trace["totals"]["llm_calls"],
        "tokens": trace["totals"]["input_tokens"] + trace["totals"]["output_tokens"],
        "latency_s": trace["totals"]["total_latency_s"],
        "trace": str(trace_path.relative_to(ROOT)),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="*", help="only these run IDs")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()

    golden = json.loads(GOLDEN.read_text())
    run_ids = args.runs or [c["run_id"] for c in golden["cases"]]
    print(f"Golden set: {golden['name']}, {len(run_ids)} cases, {args.workers} worker(s)\n")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(run_case, run_ids))

    print(f"{'run':<9} {'expected':<22} {'got':<29} {'stage':<12} {'conf':>5} {'shots':<7} {'time':>6}  result")
    for r in rows:
        exp = f"{r['expected_category']} @{r['expected_step']}"
        if "error" in r:
            print(f"{r['run_id']:<9} {exp:<22} ERROR: {r['error']}")
            continue
        got = f"{r['category']} @{r['failing_step']}"
        shots = ",".join(map(str, r["screenshots_fetched"])) or "-"
        print(f"{r['run_id']:<9} {exp:<22} {got:<29} {r['stage']:<12} {r['confidence']:>5.2f} "
              f"{shots:<7} {r['latency_s']:>5.0f}s  {'PASS' if r['passed'] else 'FAIL'}")

    ok = [r for r in rows if "error" not in r]
    passed = sum(r["passed"] for r in rows)
    summary = {
        "passed": passed, "total": len(rows), "pass_rate": round(passed / len(rows), 3),
        "category_accuracy": round(sum(r["category_ok"] for r in ok) / len(rows), 3),
        "step_accuracy": round(sum(r["step_ok"] for r in ok) / len(rows), 3),
        "errors": len(rows) - len(ok),
        "avg_latency_s": round(sum(r["latency_s"] for r in ok) / max(len(ok), 1), 1),
        "avg_tokens": round(sum(r["tokens"] for r in ok) / max(len(ok), 1)),
        "avg_llm_calls": round(sum(r["llm_calls"] for r in ok) / max(len(ok), 1), 1),
    }
    print(f"\nPASS {passed}/{len(rows)} ({summary['pass_rate']:.0%})  "
          f"category {summary['category_accuracy']:.0%}  step {summary['step_accuracy']:.0%}  "
          f"avg {summary['avg_latency_s']}s, {summary['avg_tokens']} tokens, "
          f"{summary['avg_llm_calls']} LLM calls per run")

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"{datetime.now():%Y%m%dT%H%M%S}.json"
    out.write_text(json.dumps({"golden_set": golden["name"], "summary": summary, "cases": rows},
                              indent=2))
    print(f"results: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
