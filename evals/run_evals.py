"""Eval runner.

    uv run python evals/run_evals.py                                  # dev split, once
    uv run python evals/run_evals.py --repeats 3 --judge --label baseline   # the Week 3 baseline
    uv run python evals/run_evals.py case_005 case_032                # some cases
    uv run python evals/run_evals.py --split heldout --final --judge  # the held-out set (Friday, once)

    MODEL_NAME=gpt-4o-mini uv run python evals/run_evals.py --label weak-model        # weakened on purpose
    PRIORAUTH_DISABLED_TOOLS=count_weeks,read_note uv run python evals/run_evals.py --label weak-tools

Prints one line per run (PASS/FAIL, the failing dimensions and why), then the scores per dimension, and saves
traces/eval_results_<timestamp>.json. `evals/report.py` turns that file into a markdown report.
The graders live in src/priorauth/evaluation.py, the judge in src/priorauth/judge.py.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from priorauth import data
from priorauth.evaluation import run_suite
from priorauth.graph import build_graph

HELDOUT_LOG = Path(__file__).resolve().parent / "heldout_runs.log"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="*", help="case IDs (default: the whole split)")
    ap.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    ap.add_argument("--final", action="store_true", help="required to run the held-out split")
    ap.add_argument("--repeats", type=int, default=1, help="run every case this many times")
    ap.add_argument("--judge", action="store_true", help="also grade faithfulness with the LLM judge")
    ap.add_argument("--label", default="", help="name for this run, kept in the results file")
    ap.add_argument("-j", "--concurrency", type=int, default=4)
    args = ap.parse_args()

    splits = data.load_splits()
    if args.cases:
        ids = args.cases
        touched = [c for c in ids if c in splits.get("heldout", [])]
    elif args.split == "all":
        ids, touched = [c for c in data.list_case_ids() if data.load_expected(c)], splits.get("heldout", [])
    else:
        ids, touched = splits[args.split], (splits[args.split] if args.split == "heldout" else [])
    if touched and not args.final:
        print(f"Refusing: {len(touched)} held-out case(s) ({', '.join(touched[:4])}…). The held-out set is run once, "
              f"at the end, with --final. Tune on the dev split.")
        return 2

    def line(r: dict) -> None:
        mark = "\033[32mPASS\033[0m" if r["passed"] else "\033[31mFAIL\033[0m"
        bad = [f"{d}: {'; '.join(v['reasons'])}" for d, v in r["dimensions"].items() if v.get("passed") is False]
        why = " | ".join(bad) if bad else f"status={r['status']}"
        cats = f"  [{', '.join(r['categories'])}]" if r["categories"] else ""
        cost = f"${r['cost_usd']:.4f}" if r["cost_usd"] is not None else "cost n/a"
        rep = f" r{r['repeat']}" if args.repeats > 1 else ""
        print(f"{mark} {r['case_id']}{rep}  {why}{cats}  ({r['trajectory']['tool_calls']} tool calls, "
              f"{r['model_calls']} model calls, {cost}, {r['latency_ms'] / 1000:.1f} s)", flush=True)

    split = "custom" if args.cases else args.split
    summary = run_suite(build_graph(), ids, args.concurrency, on_result=line, repeats=args.repeats,
                        judge=args.judge, label=args.label, split=split)

    print(f"\n{summary['passed']}/{summary['total']} runs passed every code dimension "
          f"({summary['cases']} cases × {summary['repeats']}) · model {summary['model']}"
          + (f" · tools off: {', '.join(summary['disabled_tools'])}" if summary["disabled_tools"] else ""))
    for d, s in summary["dimensions"].items():
        rng = f" (runs: {', '.join(f'{p:g}' for p in s['per_run'])})" if len(s["per_run"]) > 1 else ""
        print(f"  {d:<13} {s['mean']:5.1f}%{rng}")
    cost = (f"${summary['cost_usd']:.4f} total, ${summary['avg_cost_usd']:.4f}/run" if summary["cost_usd"] is not None
            else "cost n/a (no price for this model)")
    judge = f" · judge ${summary['judge_cost_usd']:.4f}" if summary.get("judge_cost_usd") else ""
    print(f"  {cost}{judge} · {summary['avg_latency_ms'] / 1000:.1f} s/run (p95 {summary['p95_latency_s']} s) · "
          f"{summary['avg_tool_calls']} tool calls/run")
    if summary["flaky"]:
        print(f"  flaky (pass in some runs only): {', '.join(summary['flaky'])}")
    if summary["failure_categories"]:
        print("  failure categories: " + ", ".join(f"{k} {v}" for k, v in summary["failure_categories"].items()))
    print(f"results: {summary['path']}")

    if touched:
        with HELDOUT_LOG.open("a") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')}  split={split} cases={len(ids)} "
                    f"repeats={args.repeats} model={summary['model']} passed={summary['passed']}/{summary['total']} "
                    f"results={Path(summary['path']).name} label={args.label}\n")
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
