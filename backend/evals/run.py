"""Run the golden set and print a per-case pass/fail table, failure categories, and average cost and latency.

    python -m evals.run --no-llm                 # offline, no API key (rule policy on the raw loop)
    python -m evals.run --engine pydantic-ai     # LLM via Pydantic AI (needs LLM_API_KEY)
    python -m evals.run --engine raw             # LLM via the hand-written loop
    python -m evals.run --case G03 --trace       # one case with its full trace
    python -m evals.run --week 2                 # only the week-2 harness cases (faults, injection, budgets)

Cases marked requires_llm are expected to fail with --no-llm (reported XFAIL, not counted as failures):
they are the noisy-search cases that motivate using a model at all. Cases limited to some engines
(e.g. the cost-budget case, meaningless at $0) are reported SKIP elsewhere.
Exit code is 1 if any non-XFAIL case fails.
"""

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from app import config
from app.core import planner
from app.core.trace import render

from .cases import build, categorize, grade, load_golden

RESULTS = Path(__file__).parent / "results"


async def run_case(case: dict, golden: dict, engine: str, sem: asyncio.Semaphore) -> dict:
    base = {"id": case["id"], "example": case.get("example"), "title": case["title"], "week": case.get("week", 1)}
    free = not (config.LLM_PRICE_INPUT_PER_M or config.LLM_PRICE_OUTPUT_PER_M)
    if engine not in case.get("engines", planner.ENGINES) or (case.get("max_cost_usd") is not None and free):
        # a cost-budget case can't trip on the rule policy ($0) or on a gateway priced at $0 per token
        return base | {"verdict": "SKIP", "fails": [], "status": "-", "ms": 0, "categories": {"self_corrected": {}, "final": []},
                       "totals": {"model_calls": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0},
                       "summary": "", "result": None}
    async with sem:
        box, catalog = build(case, golden)
        t = time.perf_counter()
        try:
            result = await planner.plan(box, engine)
            fails = grade(case, result, catalog)
        except Exception as e:  # noqa: BLE001 - an engine crash is a failed case, not a crashed eval
            result = {"status": "error", "trace": box.trace.to_dict(), "lines": [], "rescan": [], "summary": ""}
            fails = [f"crashed: {type(e).__name__}: {e}"]
        ms = round((time.perf_counter() - t) * 1000)
    passed = not fails
    if engine == "rules" and case["requires_llm"]:
        verdict = "XPASS" if passed else "XFAIL"
    else:
        verdict = "PASS" if passed else "FAIL"
    return base | {"verdict": verdict, "fails": fails, "status": result["status"], "ms": ms,
                   "totals": result["trace"]["totals"], "categories": categorize(result, fails),
                   "summary": result.get("summary", ""), "result": result}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=planner.ENGINES, default="pydantic-ai")
    ap.add_argument("--no-llm", action="store_true", help="same as --engine rules")
    ap.add_argument("--case", action="append", help="run only these case ids (repeatable)")
    ap.add_argument("--week", type=int, help="only cases added in this week")
    ap.add_argument("--trace", action="store_true", help="print the trace of every case (default: failures only)")
    ap.add_argument("--concurrency", type=int, default=2, help="parallel cases for LLM engines (mind the provider rate limit)")
    ap.add_argument("--out", help="results file name (default: results/<engine>.json)")
    args = ap.parse_args()
    engine = "rules" if args.no_llm else args.engine
    if engine != "rules" and not planner.llm_available():
        print("LLM_API_KEY is not set - run with --no-llm, or add the key to .env", file=sys.stderr)
        return 2

    golden = load_golden()
    cases = [c for c in golden["cases"] if (not args.case or c["id"] in args.case)
             and (not args.week or c.get("week", 1) == args.week)]
    sem = asyncio.Semaphore(1 if engine == "rules" else max(1, args.concurrency))
    rows = asyncio.run(_gather(cases, golden, engine, sem))

    print(f"\nGolden set · engine={engine} · {len(rows)} cases\n")
    print(f"{'case':<5} {'ex':<3} {'verdict':<6} {'status':<22} {'model':>5} {'tools':>5} {'tokens':>7} {'cost $':>8} {'ms':>6}  title / failed checks")
    print("-" * 128)
    for r in rows:
        t = r["totals"]
        tok = t["input_tokens"] + t["output_tokens"]
        print(f"{r['id']:<5} {r['example'] or '':<3} {r['verdict']:<6} {r['status']:<22} {t['model_calls']:>5} "
              f"{t['tool_calls']:>5} {tok:>7} {t.get('cost_usd', 0):>8.4f} {r['ms']:>6}  {r['title'][:58]}")
        for f in r["fails"]:
            print(f"{'':<46}↳ {f}")
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in ("PASS", "FAIL", "XFAIL", "XPASS", "SKIP")}
    ran = [r for r in rows if r["verdict"] != "SKIP"]
    n = max(1, len(ran))
    tokens = sum(r["totals"]["input_tokens"] + r["totals"]["output_tokens"] for r in ran)
    cost = sum(r["totals"].get("cost_usd", 0) for r in ran)
    lat = sorted(r["ms"] for r in ran) or [0]
    avg = {"cost_usd": round(cost / n, 5), "latency_ms": round(sum(lat) / n), "p50_ms": lat[len(lat) // 2],
           "p90_ms": lat[min(len(lat) - 1, int(len(lat) * 0.9))], "tokens": round(tokens / n),
           "model_calls": round(sum(r["totals"]["model_calls"] for r in ran) / n, 1)}
    print("-" * 128)
    print(f"PASS {counts['PASS']}  FAIL {counts['FAIL']}  XFAIL {counts['XFAIL']} (needs an LLM)  XPASS {counts['XPASS']}  SKIP {counts['SKIP']}")
    print(f"per run: avg ${avg['cost_usd']:.4f} · avg {avg['latency_ms']} ms (p50 {avg['p50_ms']}, p90 {avg['p90_ms']}) · "
          f"avg {avg['tokens']} tokens · avg {avg['model_calls']} model calls  ·  total ${cost:.4f}")

    taxonomy = {"self_corrected": {}, "final": {}}
    for r in ran:
        for k, v in r["categories"]["self_corrected"].items():
            taxonomy["self_corrected"][k] = taxonomy["self_corrected"].get(k, 0) + v
        for k in r["categories"]["final"]:
            taxonomy["final"][k] = taxonomy["final"].get(k, 0) + 1
    print("failure categories · caught and corrected during runs:",
          ", ".join(f"{k} {v}" for k, v in sorted(taxonomy["self_corrected"].items())) or "none")
    print("failure categories · final (failed cases):",
          ", ".join(f"{k} {v}" for k, v in sorted(taxonomy["final"].items())) or "none")

    for r in ran:
        if args.trace or r["verdict"] == "FAIL":
            print(f"\n[{r['id']}] {r['title']}\n{render(r['result']['trace'])}\n  summary: {r['summary']}")

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / (args.out or f"{engine}.json")
    out.write_text(json.dumps({
        "engine": engine, "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "counts": counts,
        "per_run": avg, "total_cost_usd": round(cost, 5), "taxonomy": taxonomy,
        "cases": [{k: r[k] for k in ("id", "example", "week", "title", "verdict", "fails", "status", "ms", "totals",
                                     "categories", "summary")} for r in rows],
    }, indent=1, ensure_ascii=False))
    print(f"\nSaved {out.relative_to(Path.cwd()) if out.is_relative_to(Path.cwd()) else out}")
    return 1 if counts["FAIL"] else 0


async def _gather(cases, golden, engine, sem):
    return await asyncio.gather(*(run_case(c, golden, engine, sem) for c in cases))


if __name__ == "__main__":
    sys.exit(main())
