"""Average cost and latency per run, read from the traces themselves.

Week 2 Friday asks for the average cost and latency per run across the golden
set. evals/results/*.json cannot answer the cost half: it stores one combined
token count, and input and output are priced 5x apart, so a combined number
cannot be turned back into money. The traces keep the split per step, so this
reads those instead.

Runs saved before cost existed are priced here from their token counts at the
same published rates - see src/pricing.py. That is a recomputation, not a
recorded figure, and it is labelled as one in the output. The distinction
matters: a recorded cost is what the run's own header said, a recomputed one
is what today's rate table says about yesterday's tokens.

    python src/report.py
    python src/report.py --by-scenario
"""
import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pricing  # noqa: E402

TRACES = Path("traces")


def _system(name):
    return "pydantic" if "-pydantic-" in name else "raw-loop"


def load_runs(where=TRACES):
    runs = []
    for f in sorted(Path(where).glob("*.jsonl")):
        lines = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
        if not lines:
            continue
        head, events = lines[0], lines[1:]
        totals = head.get("totals") or {}
        steps = [e for e in events if e.get("kind") == "model_call"]
        if not steps:
            continue

        recorded = totals.get("cost_usd")
        if recorded is None:
            recomputed = sum(pricing.cost_usd(e.get("prompt_tokens"),
                                              e.get("completion_tokens"),
                                              head.get("model"))
                             for e in steps)
            cost, basis = round(recomputed, 6), "recomputed"
        else:
            cost, basis = recorded, "recorded"

        runs.append({
            "file": f.name,
            "scenario": head.get("scenario"),
            "system": _system(f.name),
            "steps": len(steps),
            "cost_usd": cost,
            "cost_basis": basis,
            "latency_ms": totals.get("latency_ms"),
            "prompt_tokens": totals.get("prompt_tokens"),
            "completion_tokens": totals.get("completion_tokens"),
        })
    return runs


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else None


def summarise(runs):
    by = defaultdict(list)
    for r in runs:
        by[r["system"]].append(r)
    by["ALL"] = runs
    return by


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--by-scenario", action="store_true")
    ap.add_argument("--dir", default=str(TRACES))
    args = ap.parse_args()

    runs = load_runs(args.dir)
    if not runs:
        print(f"no traces in {args.dir}")
        return 1

    recomputed = sum(r["cost_basis"] == "recomputed" for r in runs)
    print(f"{len(runs)} runs from {args.dir}/")
    print(f"cost is notional: {pricing.basis()['reason']}")
    print(f"priced as {pricing.basis()['priced_as']} at "
          f"${pricing.basis()['usd_per_mtok_in']}/${pricing.basis()['usd_per_mtok_out']} "
          f"per MTok (in/out)")
    if recomputed:
        print(f"{recomputed} of {len(runs)} runs predate per-step cost and are "
              f"recomputed from their token counts")
    print()

    print(f"{'system':12} {'runs':>5} {'cost/run':>10} {'latency/run':>12} "
          f"{'steps':>6} {'tokens/run':>11}")
    print("-" * 60)
    for name, rs in sorted(summarise(runs).items()):
        lat = _mean([r["latency_ms"] for r in rs])
        tok = _mean([(r["prompt_tokens"] or 0) + (r["completion_tokens"] or 0) for r in rs])
        print(f"{name:12} {len(rs):>5} "
              f"{pricing.fmt(_mean([r['cost_usd'] for r in rs])):>10} "
              f"{(str(round(lat / 1000, 1)) + 's') if lat else 'n/a':>12} "
              f"{_mean([r['steps'] for r in rs]):>6.1f} "
              f"{tok:>11,.0f}")

    if args.by_scenario:
        print()
        per = defaultdict(list)
        for r in runs:
            per[r["scenario"]].append(r)
        print(f"{'scenario':10} {'runs':>5} {'cost/run':>10} {'latency/run':>12}")
        print("-" * 42)
        for sid, rs in sorted(per.items()):
            lat = _mean([r["latency_ms"] for r in rs])
            print(f"{sid:10} {len(rs):>5} "
                  f"{pricing.fmt(_mean([r['cost_usd'] for r in rs])):>10} "
                  f"{(str(round(lat / 1000, 1)) + 's') if lat else 'n/a':>12}")

    costs = [r["cost_usd"] for r in runs]
    print()
    print(f"cheapest run {pricing.fmt(min(costs))} | dearest {pricing.fmt(max(costs))} "
          f"| {max(costs) / min(costs):.1f}x spread")
    print(f"total across all saved runs {pricing.fmt(sum(costs))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
