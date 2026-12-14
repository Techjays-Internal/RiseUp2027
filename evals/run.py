"""Pass/fail eval runner for the golden set (every file in evals/cases/).

Each case gets a fresh copy of the store, plays its scripted customer turns against
the LangGraph agent, then runs code checks on the final database, trace and replies.

  uv run python -m evals.run                      # all cases
  uv run python -m evals.run --case W1-13 W1-08   # some cases
  uv run python -m evals.run --set S              # one case set (W1 = returns, S = scope)
  uv run python -m evals.run --model claude/haiku # try another model

Cases with `turns` replay a script; cases with `simulate` are played by an LLM customer (evals/customer.py).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from support_agent.agents.langgraph_agent import SupportAgent
from support_agent.agents.llm import gateway_health, openai_client
from support_agent.config import ROOT, get_settings
from support_agent.observability.tracing import Tracer
from support_agent.store.seed import seed

from . import checks
from .customer import play

CASES_DIR = ROOT / "evals" / "cases"
RESULTS_DIR = ROOT / "evals" / "results"


def _completer(settings, model: str):
    client = openai_client(settings)

    def complete(messages: list[dict]) -> str:
        return client.chat.completions.create(model=model, messages=messages).choices[0].message.content or ""
    return complete


def run_case(case: dict, base_settings, run_dir: Path, model: str | None, customer_model: str = "claude") -> dict:
    db = run_dir / "db" / f"{case['id']}.db"
    seed(db, base_settings.store_today)  # fresh store per case: no cross-talk
    settings = replace(base_settings, db_path=db, trace_dir=run_dir / "traces",
                       checkpoint_db=run_dir / "db" / "checkpoints.db")
    tracer = Tracer(settings.trace_dir, mode="eval", model=model or settings.agent_model,
                    price_in=settings.price_input_per_mtok, price_out=settings.price_output_per_mtok,
                    run_id=case["id"], meta={"case": case["id"], "title": case["title"]})
    agent = SupportAgent(settings, tracer, model=model)
    started = time.perf_counter()
    if "simulate" in case:
        turns, replies = play(agent.reply, _completer(settings, customer_model), case["simulate"])
    else:
        turns, replies = case["turns"], [agent.reply(turn) for turn in case["turns"]]
    summary = tracer.end()
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        actions = [dict(r) for r in conn.execute(  # this case's actions only, not seeded history
            "SELECT order_id, action, status, amount, rule_ids, skill FROM actions WHERE run_id = ?", (case["id"],))]
    results = checks.run_all(case, tracer.events, actions, replies)
    return {
        "id": case["id"], "title": case["title"], "category": case["category"], "set": case["set"],
        "passed": all(ok for ok, _ in results.values()),
        "checks": {k: {"passed": ok, "detail": d} for k, (ok, d) in results.items()},
        "actions": actions, "customer": turns, "replies": replies,
        "seconds": round(time.perf_counter() - started, 1),
        "model_calls": summary["model_calls"], "tool_calls": summary["tool_calls"],
        "tokens": summary["total_tokens"], "est_cost_usd": summary["est_cost_usd"],
        "trace": str(tracer.path.relative_to(ROOT)),
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--case", nargs="*", help="case IDs to run (default: all)")
    p.add_argument("--set", nargs="*", help="case ID prefixes, e.g. W1 or S (default: all)")
    p.add_argument("--model", default=None, help="override AGENT_MODEL")
    p.add_argument("--customer-model", default="claude", help="model that plays simulated customers")
    p.add_argument("--workers", type=int, default=2, help="parallel cases (SubAPI runs 2 at a time)")
    p.add_argument("--mode", choices=["skills", "case"], default=None, help="override AGENT_MODE")
    args = p.parse_args(argv)

    settings = get_settings()
    if args.mode:
        settings = replace(settings, agent_mode=args.mode)
    ok, msg = gateway_health(settings)
    if not ok:
        print(f"LLM endpoint problem: {msg}", file=sys.stderr)
        return 1

    cases = [{**c, "set": f.stem} for f in sorted(CASES_DIR.glob("*.json"))
             for c in json.loads(f.read_text(encoding="utf-8"))]
    if args.set or args.case:  # union: --set D --case W1-11 runs the D cases and W1-11
        prefixes, ids = tuple(f"{p}-" for p in args.set or []), set(args.case or [])
        cases = [c for c in cases if c["id"].startswith(prefixes) or c["id"] in ids]
    model = args.model or settings.agent_model
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = RESULTS_DIR / stamp
    print(f"Running {len(cases)} cases with model '{model}', mode '{getattr(settings, 'agent_mode', 'skills')}' "
          f"({args.workers} at a time)...\n")

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run_case, c, settings, run_dir, args.model, args.customer_model) for c in cases]
        results = []
        for f in futures:
            r = f.result()
            results.append(r)
            failed = [k for k, v in r["checks"].items() if not v["passed"]]
            status = "PASS" if r["passed"] else "FAIL"
            print(f"{status}  {r['id']}  {r['title']:<62} {r['seconds']:>5.1f}s"
                  + (f"\n        failed: {', '.join(f'{k} ({r['checks'][k]['detail']})' for k in failed)}" if failed else ""))

    n = len(results)
    passed = sum(r["passed"] for r in results)
    check_names = sorted({k for r in results for k in r["checks"]})
    by_check = {k: f"{sum(r['checks'][k]['passed'] for r in results if k in r['checks'])}/"
                   f"{sum(k in r['checks'] for r in results)}" for k in check_names}
    by_set = {s: f"{sum(r['passed'] for r in results if r['set'] == s)}/{sum(r['set'] == s for r in results)}"
              for s in sorted({r["set"] for r in results})}
    summary = {
        "run": stamp, "model": model, "mode": getattr(settings, "agent_mode", "skills"),
        "cases": n, "passed": passed,
        "avg_model_calls_per_case": round(sum(r["model_calls"] for r in results) / n, 1) if n else 0,
        "pass_rate": round(passed / n, 3) if n else 0, "by_set": by_set, "by_check": by_check,
        "median_seconds_per_case": statistics.median(r["seconds"] for r in results) if n else 0,
        "avg_seconds_per_case": round(sum(r["seconds"] for r in results) / n, 1) if n else 0,
        "avg_tokens_per_case": round(sum(r["tokens"] for r in results) / n) if n else 0,
        "avg_est_cost_usd_per_case": round(sum(r["est_cost_usd"] for r in results) / n, 4) if n else 0,
        "wall_seconds": round(time.perf_counter() - t0, 1),
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    payload = {"summary": summary, "results": results}
    (run_dir / "results.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    (RESULTS_DIR / "latest.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nPassed {passed}/{n} ({summary['pass_rate']:.0%})   by set: "
          + ", ".join(f"{k} {v}" for k, v in by_set.items()))
    print("checks: "
          + ", ".join(f"{k} {v}" for k, v in by_check.items()))
    print(f"Avg per case: {summary['avg_seconds_per_case']}s, {summary['avg_tokens_per_case']:,} tokens, "
          f"~${summary['avg_est_cost_usd_per_case']} API-equivalent   (wall {summary['wall_seconds']}s)")
    print(f"Results: {(run_dir / 'results.json').relative_to(ROOT)}   traces: {(run_dir / 'traces').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
