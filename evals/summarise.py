"""Print the comparison of the two engines from the saved eval results.

  python evals/summarise.py

Reads evals/results/<engine>.json. Token counts are what the gateway reported.
Cost is an estimate at the rates in RATES below, not a bill: the gateway runs on
a subscription. The rates are assumptions and must be checked before quoting.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RATES = {"input_per_million_usd": 3.0, "output_per_million_usd": 15.0}  # ASSUMED, verify
ENGINES = ["raw", "langgraph"]


def cost(row: dict) -> float:
    return (row["prompt_tokens"] * RATES["input_per_million_usd"]
            + row["completion_tokens"] * RATES["output_per_million_usd"]) / 1_000_000


def main() -> None:
    data = {}
    for e in ENGINES:
        p = ROOT / "evals" / "results" / f"{e}.json"
        if p.exists():
            data[e] = {r["case"]: r for r in json.loads(p.read_text(encoding="utf-8"))["rows"]}
    if not data:
        sys.exit("no results in evals/results/, run evals/run_evals.py first")
    engines = [e for e in ENGINES if e in data]
    cases = list(data[engines[0]])
    print("| Case | " + " | ".join(f"{e}" for e in engines) + " | " + " | ".join(f"{e} sent back" for e in engines) + " |")
    print("|---|" + "---|" * (2 * len(engines)))
    for c in cases:
        res = " | ".join("PASS" if data[e][c]["passed"] else "FAIL" for e in engines)
        back = " | ".join(str(data[e][c]["rejections"]) for e in engines)
        print(f"| {c} | {res} | {back} |")
    print("\n| Engine | Passed | Avg model calls | Avg tokens in | Avg tokens out | Avg est. cost (USD) | Avg seconds | "
          "Reports sent back |")
    print("|---|---|---|---|---|---|---|---|")
    for e in engines:
        rows = list(data[e].values())
        n = len(rows)
        print(f"| {e} | {sum(r['passed'] for r in rows)} of {n} | {sum(r['model_calls'] for r in rows) / n:.1f} | "
              f"{round(sum(r['prompt_tokens'] for r in rows) / n):,} | "
              f"{round(sum(r['completion_tokens'] for r in rows) / n):,} | "
              f"{sum(cost(r) for r in rows) / n:.3f} | {sum(r['seconds'] for r in rows) / n:.1f} | "
              f"{sum(r['rejections'] for r in rows)} |")
    for e in engines:
        for r in data[e].values():
            if not r["passed"]:
                print(f"\nFAIL {e} {r['case']}: {'; '.join(r['notes'])}")


if __name__ == "__main__":
    main()
