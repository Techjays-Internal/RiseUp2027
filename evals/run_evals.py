"""Pass/fail runner for the golden set.

    uv run python evals/run_evals.py                    # all cases
    uv run python evals/run_evals.py case_001 case_005  # a subset
    uv run python evals/run_evals.py -j 1               # sequential

Prints one PASS/FAIL line per case with the reason, then the total, and saves
traces/eval_results_<timestamp>.json next to the per-run traces. The checks live in
src/priorauth/evaluation.py.
"""
from __future__ import annotations

import argparse
import sys

from priorauth.evaluation import run_suite
from priorauth.graph import build_graph


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="*", help="case IDs (default: all with expected.json)")
    ap.add_argument("-j", "--concurrency", type=int, default=3)
    args = ap.parse_args()

    def line(r: dict) -> None:
        mark = "\033[32mPASS\033[0m" if r["passed"] else "\033[31mFAIL\033[0m"
        why = "; ".join(r["reasons"]) if r["reasons"] else f"status={r['status']}"
        cats = f"  [{', '.join(r['categories'])}]" if r["categories"] else ""
        cost = f"${r['cost_usd']:.4f}" if r["cost_usd"] is not None else "cost n/a"
        print(f"{mark} {r['case_id']}  {why}{cats}  ({r['model_calls']} model calls, "
              f"{r['tokens_in']}→{r['tokens_out']} tok, {cost}, {r['latency_ms']} ms)", flush=True)

    summary = run_suite(build_graph(), args.cases or None, args.concurrency, on_result=line)
    cost = (f"${summary['cost_usd']:.4f} total, ${summary['avg_cost_usd']:.4f}/case"
            if summary["cost_usd"] is not None else "cost n/a (no price for this model)")
    print(f"\n{summary['passed']}/{summary['total']} passed · model {summary['model']} · "
          f"{summary['tokens_in']}→{summary['tokens_out']} tokens · {cost} · avg {summary['avg_latency_ms']} ms/case")
    if summary["failure_categories"]:
        print("failure categories: " + ", ".join(f"{k} {v}" for k, v in summary["failure_categories"].items()))
    print(f"results: {summary['path']}")
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
