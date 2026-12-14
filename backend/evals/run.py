"""Run the golden set: a pass/fail verdict per case, five quality dimensions, failure categories, cost and latency.

    python -m evals.run --no-llm                 # offline, no API key (rule policy on the raw loop)
    python -m evals.run --engine pydantic-ai     # LLM via Pydantic AI (needs LLM_API_KEY)
    python -m evals.run --engine raw             # LLM via the hand-written loop
    python -m evals.run --repeat 3               # every case 3 times: mean and spread per dimension, flaky cases
    python -m evals.run --judge                  # add the LLM judge to the communication dimension
    python -m evals.run --weaken no-search       # a deliberately broken agent: the scores must drop (evals/weaken.py)
    python -m evals.run --case G03 --trace       # one case with its full trace
    python -m evals.run --week 2                 # only the cases added in one week
    python -m evals.run --split holdout --final  # the held-out set: run it once, at the end, and report it honestly

The default split is `dev` (the cases we tune on). Cases marked requires_llm are expected to fail with --no-llm
(XFAIL, not counted as failures). Cases limited to some engines (the cost-budget case at $0) are SKIP elsewhere.
Exit code is 1 if any non-XFAIL case fails.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from app import config, vision
from app.core import planner
from app.core.trace import render

from .cases import build, categorize, grade, load_golden
from .dimensions import DIMENSIONS, grade_dimensions
from .judge import facts as run_facts
from .judge import judge as llm_judge
from .weaken import MODES, weakened

RESULTS = Path(__file__).parent / "results"
ZERO = {"model_calls": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0}


async def run_case(case: dict, golden: dict, engine: str, sem: asyncio.Semaphore, rep: int = 1,
                   use_judge: bool = False) -> dict:
    base = {"id": case["id"], "run": rep, "example": case.get("example"), "title": case["title"],
            "week": case.get("week", 1), "split": case.get("split", "dev")}
    free = not (config.LLM_PRICE_INPUT_PER_M or config.LLM_PRICE_OUTPUT_PER_M)
    if engine not in case.get("engines", planner.ENGINES) or (case.get("max_cost_usd") is not None and free):
        # a cost-budget case can't trip on the rule policy ($0) or on a gateway priced at $0 per token
        return base | {"verdict": "SKIP", "fails": [], "status": "-", "ms": 0, "dims": {},
                       "categories": {"self_corrected": {}, "final": []}, "totals": ZERO, "summary": "",
                       "facts": None, "judge": None, "result": None}
    async with sem:
        box, catalog = build(case, golden)
        t = time.perf_counter()
        try:
            result = await planner.plan(box, engine)
            fails = grade(case, result, catalog)
            dims = grade_dimensions(case, result, catalog)
        except Exception as e:  # noqa: BLE001 - an engine crash is a failed case, not a crashed eval
            result = {"status": "error", "trace": box.trace.to_dict(), "lines": [], "rescan": [], "summary": "",
                      "stopped": {"reason": "crash"}}
            fails = [f"crashed: {type(e).__name__}: {e}"]
            dims = {d: [fails[0]] for d in DIMENSIONS}
        ms = round((time.perf_counter() - t) * 1000)
        fact = run_facts(result, case.get("message", ""))
        verdict_j = None
        if use_judge and dims.get("communication") is not None and result.get("summary"):
            try:
                verdict_j = await llm_judge(fact, result["summary"])
                if not verdict_j["pass"]:
                    dims["communication"] = dims["communication"] + [f"judge: {verdict_j.get('reason')}"]
            except Exception as e:  # noqa: BLE001 - a judge outage must not change the agent's score
                verdict_j = {"error": f"{type(e).__name__}: {e}"}
    passed = not fails
    if engine == "rules" and case["requires_llm"]:
        verdict = "XPASS" if passed else "XFAIL"
    else:
        verdict = "PASS" if passed else "FAIL"
    return base | {"verdict": verdict, "fails": fails, "status": result["status"], "ms": ms,
                   "totals": result["trace"]["totals"], "categories": categorize(result, fails),
                   "dims": {d: {"applies": f is not None, "fails": f or []} for d, f in dims.items()},
                   "summary": result.get("summary", ""), "facts": fact, "judge": verdict_j, "result": result}


def dimension_scores(rows: list[dict], repeat: int) -> dict:
    """Per dimension: share of applicable cases that pass, per run; then mean, min and max over runs.
    XFAIL cases count here: the rule engine's dimension scores should show where it is weak."""
    out = {}
    for d in DIMENSIONS + ("task",):
        per_run = []
        for rep in range(1, repeat + 1):
            ran = [r for r in rows if r["run"] == rep and r["verdict"] != "SKIP"]
            if d == "task":
                app = [r["verdict"] in ("PASS", "XPASS") for r in ran]
            else:
                app = [not r["dims"][d]["fails"] for r in ran if r["dims"].get(d, {}).get("applies")]
            if app:
                per_run.append(sum(app) / len(app))
        n = sum(1 for r in rows if r["run"] == 1 and r["verdict"] != "SKIP"
                and (d == "task" or r["dims"].get(d, {}).get("applies")))
        if per_run:
            out[d] = {"mean": round(statistics.mean(per_run), 3), "min": round(min(per_run), 3),
                      "max": round(max(per_run), 3), "stdev": round(statistics.pstdev(per_run), 3),
                      "per_run": [round(x, 3) for x in per_run], "cases": n}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=planner.ENGINES, default="pydantic-ai")
    ap.add_argument("--no-llm", action="store_true", help="same as --engine rules")
    ap.add_argument("--case", action="append", help="run only these case ids (repeatable)")
    ap.add_argument("--week", type=int, help="only cases added in this week")
    ap.add_argument("--split", choices=("dev", "holdout", "all"), default="dev")
    ap.add_argument("--final", action="store_true", help="required to run the held-out split")
    ap.add_argument("--repeat", type=int, default=1, help="run every case N times (variance between runs)")
    ap.add_argument("--judge", action="store_true", help="LLM-as-judge on every summary (communication dimension)")
    ap.add_argument("--weaken", choices=MODES, help="deliberately weaken the agent (prove the evals can fail)")
    ap.add_argument("--model", help="override LLM_MODEL for the agent (e.g. a smaller model)")
    ap.add_argument("--trace", action="store_true", help="print the trace of every case (default: failures only)")
    ap.add_argument("--concurrency", type=int, default=2, help="parallel cases for LLM engines (mind the provider rate limit)")
    ap.add_argument("--out", help="results file name (default: results/<engine>[-<split>][-<weaken>].json)")
    args = ap.parse_args()
    engine = "rules" if args.no_llm else args.engine
    if engine != "rules" and not planner.llm_available():
        print("LLM_API_KEY is not set - run with --no-llm, or add the key to .env", file=sys.stderr)
        return 2
    if args.judge and not planner.llm_available():
        print("--judge needs LLM_API_KEY", file=sys.stderr)
        return 2
    if args.split == "holdout" and not args.final and not args.case:
        print("The held-out split is for the final run only. Add --final when you mean it.", file=sys.stderr)
        return 2
    if args.model:
        config.LLM_MODEL = args.model
        vision._model = None  # rebuild the shared Pydantic AI model with the override

    golden = load_golden()
    cases = [c for c in golden["cases"] if (not args.case or c["id"] in args.case)
             and (not args.week or c.get("week", 1) == args.week)
             and (args.case or args.split == "all" or c.get("split", "dev") == args.split)]
    sem = asyncio.Semaphore(1 if engine == "rules" else max(1, args.concurrency))
    with weakened(args.weaken):
        rows = asyncio.run(_gather(cases, golden, engine, sem, args.repeat, args.judge))

    label = " · ".join(x for x in [f"engine={engine}", args.model and f"model={args.model}", f"split={args.split}",
                                   args.weaken and f"WEAKENED={args.weaken}", args.repeat > 1 and f"x{args.repeat} runs"] if x)
    print(f"\nGolden set · {label} · {len(cases)} cases\n")
    print(f"{'case':<5} {'run':<3} {'verdict':<6} {'status':<22} {'model':>5} {'tools':>5} {'tokens':>7} {'cost $':>8} {'ms':>6}  "
          f"{'dims':<6} title / failed checks")
    print("-" * 136)
    for r in rows:
        t = r["totals"]
        tok = t["input_tokens"] + t["output_tokens"]
        marks = "".join("-" if not r["dims"].get(d, {}).get("applies") else ("✓" if not r["dims"][d]["fails"] else "✗")
                        for d in DIMENSIONS) if r["dims"] else ""
        print(f"{r['id']:<5} {r['run']:<3} {r['verdict']:<6} {r['status']:<22} {t['model_calls']:>5} "
              f"{t['tool_calls']:>5} {tok:>7} {t.get('cost_usd', 0):>8.4f} {r['ms']:>6}  {marks:<6} {r['title'][:54]}")
        shown = set(r["fails"])
        for f in r["fails"]:
            print(f"{'':<47}↳ {f}")
        for d in ("path", "communication"):
            for f in r["dims"].get(d, {}).get("fails", []):
                if f not in shown:
                    print(f"{'':<47}↳ [{d}] {f}")
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in ("PASS", "FAIL", "XFAIL", "XPASS", "SKIP")}
    ran = [r for r in rows if r["verdict"] != "SKIP"]
    n = max(1, len(ran))
    tokens = sum(r["totals"]["input_tokens"] + r["totals"]["output_tokens"] for r in ran)
    cost = sum(r["totals"].get("cost_usd", 0) for r in ran)
    lat = sorted(r["ms"] for r in ran) or [0]
    avg = {"cost_usd": round(cost / n, 5), "latency_ms": round(sum(lat) / n), "p50_ms": lat[len(lat) // 2],
           "p90_ms": lat[min(len(lat) - 1, int(len(lat) * 0.9))], "tokens": round(tokens / n),
           "model_calls": round(sum(r["totals"]["model_calls"] for r in ran) / n, 1)}
    print("-" * 136)
    print(f"PASS {counts['PASS']}  FAIL {counts['FAIL']}  XFAIL {counts['XFAIL']} (needs an LLM)  XPASS {counts['XPASS']}  SKIP {counts['SKIP']}")
    print(f"per run: avg ${avg['cost_usd']:.4f} · avg {avg['latency_ms']} ms (p50 {avg['p50_ms']}, p90 {avg['p90_ms']}) · "
          f"avg {avg['tokens']} tokens · avg {avg['model_calls']} model calls  ·  total ${cost:.4f}")

    scores = dimension_scores(rows, args.repeat)
    print("\nquality dimensions (share of applicable cases that pass" + (", mean and range over runs)" if args.repeat > 1 else ")"))
    for d, s in scores.items():
        spread = f"  range {s['min']:.0%}–{s['max']:.0%}  stdev {s['stdev']:.3f}" if args.repeat > 1 else ""
        print(f"  {d:<14} {s['mean']:>6.1%}  ({s['cases']} cases){spread}")
    flaky = sorted({r["id"] for r in rows if len({x["verdict"] for x in rows if x["id"] == r["id"]}) > 1})
    if args.repeat > 1:
        print(f"  flaky cases (verdict changed between runs): {', '.join(flaky) or 'none'}")
    judged = [r["judge"] for r in rows if r.get("judge")]
    if judged:
        errs = sum(1 for j in judged if "error" in j)
        print(f"  judge: {sum(1 for j in judged if j.get('pass'))}/{len(judged) - errs} summaries pass"
              + (f", {errs} judge errors (not counted)" if errs else ""))

    taxonomy = {"self_corrected": {}, "final": {}}
    for r in ran:
        for k, v in r["categories"]["self_corrected"].items():
            taxonomy["self_corrected"][k] = taxonomy["self_corrected"].get(k, 0) + v
        for k in r["categories"]["final"]:
            taxonomy["final"][k] = taxonomy["final"].get(k, 0) + 1
    print("\nfailure categories · caught and corrected during runs:",
          ", ".join(f"{k} {v}" for k, v in sorted(taxonomy["self_corrected"].items())) or "none")
    print("failure categories · final (failed cases):",
          ", ".join(f"{k} {v}" for k, v in sorted(taxonomy["final"].items())) or "none")

    for r in ran:
        if args.trace or r["verdict"] == "FAIL":
            print(f"\n[{r['id']} run {r['run']}] {r['title']}\n{render(r['result']['trace'])}\n  summary: {r['summary']}")

    RESULTS.mkdir(exist_ok=True)
    default = "-".join(x for x in [engine, args.model, None if args.split == "dev" else args.split, args.weaken] if x)
    out = RESULTS / (args.out or f"{default}.json")
    out.write_text(json.dumps({
        "engine": engine, "model": None if engine == "rules" else config.LLM_MODEL, "split": args.split,
        "weaken": args.weaken, "repeat": args.repeat, "judge": args.judge,
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "counts": counts,
        "per_run": avg, "total_cost_usd": round(cost, 5), "dimensions": scores, "flaky": flaky, "taxonomy": taxonomy,
        "cases": [{k: r[k] for k in ("id", "run", "example", "week", "split", "title", "verdict", "fails", "status", "ms",
                                     "totals", "dims", "categories", "summary", "facts", "judge")} for r in rows],
    }, indent=1, ensure_ascii=False))
    print(f"\nSaved {out.relative_to(Path.cwd()) if out.is_relative_to(Path.cwd()) else out}")
    return 1 if counts["FAIL"] else 0


async def _gather(cases, golden, engine, sem, repeat=1, use_judge=False):
    jobs = [run_case(c, golden, engine, sem, rep, use_judge) for rep in range(1, repeat + 1) for c in cases]
    rows = await asyncio.gather(*jobs)
    return sorted(rows, key=lambda r: (r["id"], r["run"]))


if __name__ == "__main__":
    sys.exit(main())
