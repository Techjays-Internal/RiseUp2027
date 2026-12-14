"""Where the money goes in a golden-set run: python -m evals.cost_report [--write-md PATH]

Reads the latest full real-model result file of each engine and the JSONL trace of every case in it. Prints a
markdown report: cost split between input and output tokens, cost by model-call position (first call, middle
calls, the last call that writes the report), and the costliest cases. Nothing here calls a model.

Prices are inferred, not quoted: haiku-5-5 is $0.10 per million input and $0.50 per million output tokens, which
reproduces the logged per-call cost exactly (the report prints the largest difference so a price change shows).
"""
from __future__ import annotations

import argparse
import json
import pathlib

from evals.run_evals import RESULTS, ROOT
from evals.tagging import load_events

INPUT_PER_M = 0.10
OUTPUT_PER_M = 0.50
MIN_FULL_RUN = 25


def latest_full_runs(results_dir: pathlib.Path) -> dict[str, dict]:
    best: dict[str, dict] = {}
    for f in sorted(results_dir.glob("*.json")):
        try:
            d = json.loads(f.read_text())
            if d.get("model") == "fake" or len(d["results"]) < MIN_FULL_RUN:
                continue
            best[d["engine"]] = {**d, "file": f.name}
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return best


def case_calls(trace_path: pathlib.Path) -> list[dict]:
    return [e for e in load_events(trace_path) if e.get("type") == "model_call"]


def breakdown(run: dict, root: pathlib.Path = ROOT) -> dict:
    """Aggregate one result file. Cases whose trace is gone are skipped and counted."""
    in_cost = out_cost = logged = 0.0
    pos = {"first call": 0.0, "middle calls": 0.0, "last call (report)": 0.0}
    cases, missing, drift = [], 0, 0.0
    for r in run["results"]:
        calls = case_calls(root / r["trace"]) if r.get("trace") else []
        if not calls:
            missing += 1
            continue
        total = 0.0
        for i, c in enumerate(calls):
            ic = c.get("input_tokens", 0) * INPUT_PER_M / 1e6
            oc = c.get("output_tokens", 0) * OUTPUT_PER_M / 1e6
            in_cost += ic
            out_cost += oc
            real = c.get("cost_usd") or 0.0
            logged += real
            drift = max(drift, abs(real - (ic + oc)))
            total += real
            pos["first call" if i == 0 else "last call (report)" if i == len(calls) - 1 else "middle calls"] += real
        cases.append((r["case"], total, len(calls)))
    n = len(cases) or 1
    return {"cases": len(cases), "missing_traces": missing, "avg_cost": logged / n, "input_share": in_cost / ((in_cost + out_cost) or 1),
            "by_position": {k: (v / (logged or 1)) for k, v in pos.items()}, "avg_calls": sum(c[2] for c in cases) / n,
            "costliest": sorted(cases, key=lambda c: -c[1])[:3], "price_drift_usd": drift}


def render(runs: dict[str, dict], root: pathlib.Path = ROOT) -> str:
    out = []
    for engine, run in sorted(runs.items()):
        b = breakdown(run, root)
        out.append(f"**{engine}** ({run.get('model')}, {b['cases']} cases, `{run['file']}`)\n")
        out.append("| Measure | Value |\n|---|---|")
        out.append(f"| Average cost per case | ${b['avg_cost']:.4f} |")
        out.append(f"| Average model calls per case | {b['avg_calls']:.1f} |")
        out.append(f"| Share of cost from input tokens | {b['input_share']:.0%} (output {1 - b['input_share']:.0%}) |")
        for k, v in b["by_position"].items():
            out.append(f"| Share of cost from the {k} | {v:.0%} |")
        out.append("| Costliest cases | " + ", ".join(f"{c} (${t:.4f}, {n} calls)" for c, t, n in b["costliest"]) + " |")
        if b["missing_traces"]:
            out.append(f"| Cases skipped (trace file missing) | {b['missing_traces']} |")
        out.append(f"| Largest gap between logged and computed per-call cost | ${b['price_drift_usd']:.7f} |\n")
    return "\n".join(out) if out else "No full real-model run found in evals/results/."


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-md", type=pathlib.Path)
    a = ap.parse_args()
    md = render(latest_full_runs(RESULTS))
    print(md)
    if a.write_md:
        a.write_md.write_text(md + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
