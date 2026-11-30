"""Run the golden evaluation dataset against the LangGraph agent.

    .venv/bin/python evals/run_evals.py               # all cases
    .venv/bin/python evals/run_evals.py --ids GD03,GD06
    .venv/bin/python evals/run_evals.py --list

Requires the subAPI gateway and internet access (MFapi.in, Alpha Vantage).
Outcomes:
  PASS            all checks passed
  FAIL            the agent behaved incorrectly
  PROVIDER_ERROR  an external provider failed (subAPI, MFapi.in, Alpha Vantage) in a way the
                  case did not deliberately cause; excluded from the pass rate
Results are saved to traces/evals/results_<timestamp>.json; each run's trace to traces/<run_id>.json.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))
sys.path.insert(0, str(ROOT))

from agent.graph_agent import run_graph_agent  # noqa: E402
from config import load_settings  # noqa: E402
from evals.checks import evaluate  # noqa: E402

DATASET = ROOT / "evals" / "golden_dataset.json"


def run_case(case: dict) -> dict:
    saved_env = {k: os.environ.get(k) for k in case.get("env", {})}
    os.environ.update(case.get("env", {}))
    try:
        settings = load_settings()
        started = time.perf_counter()
        result = run_graph_agent(case["question"], settings=settings)
        elapsed = time.perf_counter() - started
    finally:
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    trace = result.trace
    verdict = evaluate(case, trace, result.final_answer)
    return {
        "id": case["id"],
        "category": case["category"],
        "question": case["question"],
        "expected_behavior": case["expected_behavior"],
        "outcome": verdict["outcome"],
        "failure_reasons": verdict["failure_reasons"],
        "checks": verdict["checks"],
        "actual": {
            "status": trace.status,
            "tool_sequence": [f"{t.name}({json.dumps(t.arguments, ensure_ascii=False)})->{t.status}" for t in trace.tool_calls],
            "model_calls": trace.model_call_count,
            "answer_excerpt": (result.final_answer or "")[:400],
        },
        "seconds": round(elapsed, 1),
        "trace_file": f"traces/{trace.run_id}.json",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="FundLens AI golden evaluation runner")
    parser.add_argument("--ids", help="Comma-separated case IDs to run (default: all)")
    parser.add_argument("--list", action="store_true", help="List cases and exit")
    args = parser.parse_args()

    cases = json.loads(DATASET.read_text())["cases"]
    if args.list:
        for c in cases:
            print(f"{c['id']}  [{c['category']}]  {c['question']}")
        return 0
    if args.ids:
        wanted = {i.strip() for i in args.ids.split(",")}
        cases = [c for c in cases if c["id"] in wanted]

    results = []
    for case in cases:
        print(f"{case['id']} ... ", end="", flush=True)
        r = run_case(case)
        results.append(r)
        print(f"{r['outcome']:<14} {r['seconds']:>5}s  tools={len(r['actual']['tool_sequence'])}  "
              f"model_calls={r['actual']['model_calls']}  ({case['category']})")

    passed = sum(r["outcome"] == "PASS" for r in results)
    failed = sum(r["outcome"] == "FAIL" for r in results)
    provider = sum(r["outcome"] == "PROVIDER_ERROR" for r in results)
    scored = passed + failed
    rate = f"{passed / scored * 100:.1f}%" if scored else "n/a"
    verified = f"{scored}/{len(results)} cases ({provider} not verified: provider errors)"

    for r in results:
        if r["outcome"] != "PASS":
            print(f"\n--- {r['outcome']}: {r['id']} — {r['question']}")
            print(f"Expected: {r['expected_behavior']}")
            print(f"Actual:   status={r['actual']['status']}; tools={r['actual']['tool_sequence']}")
            print(f"Answer:   {r['actual']['answer_excerpt'][:300]!r}")
            print("Reasons:  " + "\n          ".join(r["failure_reasons"]))
            print(f"Trace:    {r['trace_file']}")

    print("\n" + "=" * 40)
    print(f"Total tests:     {len(results)}")
    print(f"Passed:          {passed}")
    print(f"Failed:          {failed}")
    print(f"Provider errors: {provider} (excluded from pass rate)")
    print(f"Pass rate:       {rate} (of verified cases)")
    print(f"Verified:        {verified}")
    print("=" * 40)

    out_dir = ROOT / "traces" / "evals"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"results_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps({"summary": {"total": len(results), "passed": passed, "failed": failed,
                                           "provider_errors": provider, "pass_rate": rate,
                                           "verified": verified},
                               "results": results}, indent=2, ensure_ascii=False))
    print(f"Results saved to {out.relative_to(ROOT)}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
