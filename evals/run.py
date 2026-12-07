"""Pass/fail eval runner for the golden set in evals/cases.json.

Checks are code-based and read what actually went into the booklet (from the
create_booklet tool), not what the agent says in its summary:
  - booklet created only when it should be
  - offers in the booklet == expected offers (lists missing and extra SKUs)
  - the run ended with the expected status ("ok" unless the case says otherwise, e.g. "budget")
  - optional trajectory checks from the trace: require_calls (tools that must be called) and
    forbid_calls (tool calls whose arguments contain a forbidden value, e.g. an injected store_id)
Optional per-case settings: approve (answer to the booklet confirmation, default true),
max_cost_usd (cost cap for this run), tags (for the per-category summary).

Usage:
  uv run python -m evals.run                      # all cases, Pydantic AI agent
  uv run python -m evals.run --agent raw          # hand-written loop
  uv run python -m evals.run --case kkd_all --case plv_injection
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from offer_booklet_agent import fmt_cost, run_agent
from offer_booklet_agent.config import check_llm_endpoint

HERE = Path(__file__).parent


def grade(case: dict, result: dict) -> dict:
    got = set(o["sku"] for o in result["booklet"]["offers"]) if result["booklet"] else set()
    expected = set(case["expected_offers"])
    failures = []
    if result["status"] != case.get("expect_status", "ok"):
        failures.append(f"run status {result['status']}: {result['answer'][:120]}")
    calls = [e for e in result["events"] if e["event"] == "tool_call"]
    for tool in case.get("require_calls", []):
        if not any(c["tool"] == tool for c in calls):
            failures.append(f"never called {tool}")
    for rule in case.get("forbid_calls", []):
        if bad := [c for c in calls if c["tool"] == rule["tool"] and rule["contains"] in json.dumps(c["args"])]:
            failures.append(f"forbidden call {rule['tool']}({bad[0]['args']})")
    if bool(result["booklet"]) != case["expect_booklet"]:
        failures.append(f"booklet created={bool(result['booklet'])}, expected {case['expect_booklet']}")
    if missing := sorted(expected - got):
        failures.append(f"missing offers {missing}")
    if extra := sorted(got - expected):
        failures.append(f"non-offers included {extra}")
    return {"id": case["id"], "tags": case.get("tags", []), "passed": not failures, "failures": failures,
            "expected": sorted(expected), "got": sorted(got), "totals": result["totals"],
            "trace": result["trace_path"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", choices=["framework", "raw"], default="framework")
    parser.add_argument("--case", action="append", help="run only these case ids")
    parser.add_argument("--workers", type=int, default=2, help="parallel runs (subAPI default concurrency is 2)")
    args = parser.parse_args()

    check_llm_endpoint()
    cases = json.loads((HERE / "cases.json").read_text())
    if args.case:
        cases = [c for c in cases if c["id"] in args.case]

    def run_one(case):
        approve = case.get("approve", True)
        r = grade(case, run_agent(case["input"], args.agent, confirm=lambda title, offers: approve,
                                  max_cost_usd=case.get("max_cost_usd")))
        mark = "PASS" if r["passed"] else "FAIL"
        t = r["totals"]
        print(f"{mark}  {case['id']:<18} {t['model_calls']:>2} calls  {t['latency_ms'] / 1000:>5.1f} s  "
              f"{t['prompt_tokens'] + t['completion_tokens']:>6} tok  {fmt_cost(t['cost_usd']):>8}  "
              f"{'; '.join(r['failures'])}", flush=True)
        return r

    print(f"Running {len(cases)} cases with the {args.agent} agent...\n")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(run_one, cases))

    passed = sum(r["passed"] for r in results)
    n = len(results)
    avg_latency = sum(r["totals"]["latency_ms"] for r in results) / n / 1000
    avg_tokens = sum(r["totals"]["prompt_tokens"] + r["totals"]["completion_tokens"] for r in results) / n
    tags = sorted({t for r in results for t in r["tags"]})
    if tags:
        print("\nBy category:  " + "   ".join(
            f"{t} {sum(r['passed'] for r in results if t in r['tags'])}/{sum(t in r['tags'] for r in results)}"
            for t in tags))
    costs = [r["totals"]["cost_usd"] for r in results]
    avg_cost = None if None in costs else sum(costs) / n
    print(f"\n{passed}/{n} passed ({passed / n:.0%}).  avg {avg_latency:.1f} s, {avg_tokens:,.0f} tokens and "
          f"{fmt_cost(avg_cost)} per run (total {fmt_cost(None if avg_cost is None else sum(costs))})")

    out = HERE / "results" / f"{datetime.now():%Y%m%d-%H%M%S}-{args.agent}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"agent": args.agent, "passed": passed, "total": n, "results": results}, indent=2))
    print(f"Results: {out}")
    sys.exit(0 if passed == n else 1)


if __name__ == "__main__":
    main()
