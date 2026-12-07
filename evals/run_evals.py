"""Pass/fail eval runner for the golden set.

A case passes only if: the run finished, every expected field matches exactly, and the grounding
check found no value that a tool did not return. Failed cases are sorted into categories:
wrong_tool, bad_arguments, gave_up_early, looped, hallucinated, wrong_judgment, run_error.

Usage: python evals/run_evals.py                 # all cases
       python evals/run_evals.py E02 E13         # selected cases
       python evals/run_evals.py --repeat 3      # run the set 3 times to measure variance
"""
import json
import os
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from warrantylens.agent import run_claim

WORKERS = 2  # matches SubAPI's default concurrency; more just queues
# Which tool must have run for each reason code to be backed by evidence.
NEEDS_TOOL = {
    "COVERED_IN_WINDOW": "check_supplier_contract", "OUTSIDE_WARRANTY_WINDOW": "check_supplier_contract",
    "IN_HOUSE_PART": "check_supplier_contract", "NO_CONTRACT": "check_supplier_contract",
    "DUPLICATE_CLAIM": "check_recovery_history", "CLAIM_NOT_FOUND": "get_claim",
}


def categorize(case: dict, trace: dict) -> str:
    """Put one failed case into a single category, most specific first."""
    tools = [s for s in trace["steps"] if s["type"] == "tool_call"]
    got, exp = trace["decision"] or {}, case["expect"]
    if trace["error"]:
        return "run_error"
    if (trace["stopped"] or {}).get("kind") == "LOOP_DETECTED" or any(t["status"] in ("repeated", "loop") for t in tools):
        return "looped"
    if any(t["status"] == "invalid_args" for t in tools):
        return "bad_arguments"
    if trace["grounding_errors"] or (got.get("amount") is not None and got.get("amount") != exp.get("amount")):
        return "hallucinated"
    if trace["stopped"] or (got.get("decision") == "NEEDS_INFO" and exp["decision"] != "NEEDS_INFO"):
        return "gave_up_early"
    needed = NEEDS_TOOL.get(exp.get("reason_code"))
    if needed and needed not in {t["tool"] for t in tools}:
        return "wrong_tool"
    return "wrong_judgment"


def score(case: dict) -> dict:
    trace = run_claim(case["claim_id"], persist=False, faults=case.get("faults", {}))
    got = trace["decision"] or {}
    failures = [f"{k}: expected {v!r}, got {got.get(k)!r}" for k, v in case["expect"].items() if got.get(k) != v]
    if trace["error"]:
        failures.insert(0, f"run error: {trace['error']}")
    if trace["stopped"]:
        failures.insert(0, f"stopped: {trace['stopped']['message']}")
    failures += [f"grounding: {g}" for g in trace["grounding_errors"]]
    return {"id": case["id"], "claim_id": case["claim_id"], "tests": case["tests"], "faults": case.get("faults", {}),
            "passed": not failures, "failures": failures,
            "category": categorize(case, trace) if failures else None,
            "guards": sorted({g["kind"] for g in trace["guards"]}),
            "totals": trace["totals"], "trace_file": trace.get("trace_file")}


def summarize(results: list) -> dict:
    n = len(results) or 1
    lat = [r["totals"]["latency_ms"] / 1000 for r in results] or [0]
    tok = [r["totals"]["input_tokens"] + r["totals"]["output_tokens"] for r in results] or [0]
    cost = [r["totals"]["cost_usd"] for r in results] or [0]
    cats = {}
    for r in results:
        if r["category"]:
            cats[r["category"]] = cats.get(r["category"], 0) + 1
    return {
        "passed": sum(r["passed"] for r in results), "total": len(results),
        "pass_rate": round(sum(r["passed"] for r in results) / n, 4),
        "avg_latency_s": round(statistics.mean(lat), 1), "p50_latency_s": round(statistics.median(lat), 1),
        "p95_latency_s": round(sorted(lat)[max(int(len(lat) * 0.95) - 1, 0)], 1), "max_latency_s": round(max(lat), 1),
        "avg_tokens": round(statistics.mean(tok)), "avg_cost_usd": round(statistics.mean(cost), 5),
        "total_cost_usd": round(sum(cost), 4),
        "avg_model_calls": round(statistics.mean(r["totals"]["model_calls"] for r in results), 2) if results else 0,
        "tool_retries": sum(r["totals"].get("tool_retries", 0) for r in results),
        "output_retries": sum(r["totals"].get("output_retries", 0) for r in results),
        "failure_categories": cats,
    }


def main(argv: list[str]) -> int:
    repeat = 1
    if "--repeat" in argv:
        i = argv.index("--repeat")
        repeat = int(argv[i + 1])
        del argv[i:i + 2]
    cases = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
    if argv:
        cases = [c for c in cases if c["id"] in argv or c["claim_id"] in argv]

    rounds = []
    for k in range(repeat):
        with ThreadPoolExecutor(WORKERS) as pool:
            results = list(pool.map(score, cases))
        rounds.append(results)
        print(f"\n=== round {k + 1} of {repeat} ===" if repeat > 1 else "")
        for r in results:
            t = r["totals"]
            fault = f"  [fault {','.join(f'{a}:{b}' for a, b in r['faults'].items())}]" if r["faults"] else ""
            print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['id']} {r['claim_id']}  {t['model_calls']} calls  "
                  f"{t['input_tokens'] + t['output_tokens']:>6} tok  ${t['cost_usd']:.4f}  {t['latency_ms'] / 1000:>4.0f}s  "
                  f"{r['tests']}{fault}")
            for f in r["failures"]:
                print(f"      - [{r['category']}] {f}")
        s = summarize(results)
        print(f"\n{s['passed']}/{s['total']} passed | avg {s['avg_latency_s']}s (p50 {s['p50_latency_s']}s, "
              f"p95 {s['p95_latency_s']}s) | avg {s['avg_tokens']} tokens | avg ${s['avg_cost_usd']:.4f} per run | "
              f"total ${s['total_cost_usd']:.4f}")
        if s["failure_categories"]:
            print("failure categories: " + ", ".join(f"{k}={v}" for k, v in s["failure_categories"].items()))

    all_results = [r for rnd in rounds for r in rnd]
    summary = summarize(all_results)
    if repeat > 1:
        rates = [summarize(r)["pass_rate"] for r in rounds]
        summary["rounds"] = repeat
        summary["pass_rate_by_round"] = rates
        flaky = sorted({r["id"] for r in all_results if not r["passed"]})
        summary["flaky_cases"] = flaky
        print(f"\nacross {repeat} rounds: pass rate {rates}, cases that failed at least once: {flaky or 'none'}")

    out = ROOT / "evals" / "results"
    out.mkdir(exist_ok=True)
    path = out / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps({**summary, "results": all_results}, indent=2), encoding="utf-8")
    print(f"results: {path}")
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
