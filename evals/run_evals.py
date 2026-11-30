"""Pass/fail eval runner.

A case passes only if: the run finished, every expected field matches exactly, and the grounding
check found no value that a tool did not return.

Usage: python evals/run_evals.py            # all cases
       python evals/run_evals.py E02 E13    # selected cases
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from warrantylens.agent import run_claim

WORKERS = 2  # matches SubAPI's default concurrency; more just queues


def score(case: dict) -> dict:
    trace = run_claim(case["claim_id"])
    got = trace["decision"] or {}
    failures = [f"{k}: expected {v!r}, got {got.get(k)!r}" for k, v in case["expect"].items() if got.get(k) != v]
    if trace["error"]:
        failures.insert(0, f"run error: {trace['error']}")
    failures += [f"grounding: {g}" for g in trace["grounding_errors"]]
    return {"id": case["id"], "claim_id": case["claim_id"], "tests": case["tests"], "passed": not failures,
            "failures": failures, "totals": trace["totals"], "trace_file": trace.get("trace_file")}


def main(selected: list[str]) -> int:
    cases = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
    if selected:
        cases = [c for c in cases if c["id"] in selected or c["claim_id"] in selected]
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(score, cases))

    for r in results:
        t = r["totals"]
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['id']} {r['claim_id']}  "
              f"{t['model_calls']} calls  {t['input_tokens'] + t['output_tokens']} tok  {t['latency_ms'] / 1000:.0f}s  {r['tests']}")
        for f in r["failures"]:
            print(f"      - {f}")
    passed = sum(r["passed"] for r in results)
    n = len(results) or 1
    print(f"\n{passed}/{len(results)} passed | avg {sum(r['totals']['latency_ms'] for r in results) / n / 1000:.0f}s "
          f"and {sum(r['totals']['input_tokens'] + r['totals']['output_tokens'] for r in results) // n} tokens per claim")

    out = ROOT / "evals" / "results"
    out.mkdir(exist_ok=True)
    path = out / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps({"passed": passed, "total": len(results), "results": results}, indent=2), encoding="utf-8")
    print(f"results: {path}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
