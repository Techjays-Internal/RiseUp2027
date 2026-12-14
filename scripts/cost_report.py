"""Average cost and latency per run, across golden-set result files.

    uv run python scripts/cost_report.py                     # the latest 4 full runs in traces/
    uv run python scripts/cost_report.py -n 2                # the latest 2
    uv run python scripts/cost_report.py traces/eval_results_A.json traces/eval_results_B.json

Prints Markdown tables (pasted into the README's "Cost and latency per run"). Only runs that cover the whole
golden set are picked by default, so a single-case rerun can't skew the averages.
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRACES = ROOT / "traces"


def full_runs(n: int) -> list[Path]:
    total = len([p for p in (ROOT / "cases").iterdir() if (p / "expected.json").exists()])
    picked = []
    for path in sorted(TRACES.glob("eval_results_*.json"), reverse=True):
        if json.loads(path.read_text()).get("total") == total:
            picked.append(path)
        if len(picked) == n:
            break
    return sorted(picked)


def pct(values: list[float], q: float) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, round(q * (len(values) - 1)))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("-n", type=int, default=4)
    args = ap.parse_args()
    runs = [json.loads(p.read_text()) | {"_file": p.stem} for p in (args.files or full_runs(args.n))]
    if not runs:
        raise SystemExit("no eval_results_*.json covering the full golden set in traces/")

    print("| Run | Passed | Total cost | Cost / case | Latency / case (mean) | p50 | p95 | Model calls / case |")
    print("|---|---|---|---|---|---|---|---|")
    every = []
    for run in runs:
        rs = run["results"]
        every += rs
        lat = [r["latency_ms"] / 1000 for r in rs]
        calls = statistics.mean(r["model_calls"] for r in rs)
        print(f"| `{run['_file']}` | {run['passed']}/{run['total']} | ${run['cost_usd']:.2f} | "
              f"${run['avg_cost_usd']:.4f} | {statistics.mean(lat):.1f} s | {pct(lat, .5):.1f} s | "
              f"{pct(lat, .95):.1f} s | {calls:.1f} |")
    lat = [r["latency_ms"] / 1000 for r in every]
    cost = [r["cost_usd"] for r in every if r["cost_usd"] is not None]
    print(f"| **Mean of {len(runs)} runs** | {sum(r['passed'] for r in runs)}/{sum(r['total'] for r in runs)} | "
          f"${statistics.mean(r['cost_usd'] for r in runs):.2f} | **${statistics.mean(cost):.4f}** | "
          f"**{statistics.mean(lat):.1f} s** | {pct(lat, .5):.1f} s | {pct(lat, .95):.1f} s | "
          f"{statistics.mean(r['model_calls'] for r in every):.1f} |")

    # by kind of case, across all runs: where the money and the time go
    def kind(r: dict) -> str:
        if r["expected_status"] == "no_auth_required":
            return "no auth needed (004)"
        if r["case_id"] in ("case_024", "case_025"):
            return "tool fault injected (024, 025)"
        if r["case_id"] in ("case_011", "case_021"):
            return "long, noisy chart (011, 021)"
        return "every other case"

    print("\n| Kind of case | Cost / case | Latency / case | Model calls | Most expensive single run |")
    print("|---|---|---|---|---|")
    groups: dict[str, list[dict]] = {}
    for r in every:
        groups.setdefault(kind(r), []).append(r)
    for name in ("no auth needed (004)", "every other case", "long, noisy chart (011, 021)",
                 "tool fault injected (024, 025)"):
        rs = groups.get(name, [])
        if not rs:
            continue
        c = [r["cost_usd"] or 0 for r in rs]
        print(f"| {name} | ${statistics.mean(c):.4f} | {statistics.mean(r['latency_ms'] for r in rs) / 1000:.1f} s | "
              f"{statistics.mean(r['model_calls'] for r in rs):.1f} | ${max(c):.4f} |")


if __name__ == "__main__":
    main()
