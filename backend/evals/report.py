"""Turn results files into a markdown report: scores per dimension, cost and latency, failures by category.

    python -m evals.report results/pydantic-ai.json                       # one run (the baseline report)
    python -m evals.report results/pydantic-ai.json results/raw.json      # side by side
    python -m evals.report results/before.json results/after.json --diff  # before/after, with per-case changes
    ... --out reports/baseline.md                                         # write it instead of printing
"""

import argparse
import json
import sys
from pathlib import Path

from .dimensions import DIMENSIONS

ROWS = DIMENSIONS + ("task",)


def _name(d: dict, path: str) -> str:
    bits = [d["engine"], d.get("model") or "", d.get("split") or "dev"]
    if d.get("weaken"):
        bits.append(f"WEAKENED {d['weaken']}")
    return f"{' · '.join(b for b in bits if b)} ({Path(path).name}, {d['run_at'][:10]})"


def _pct(s: dict | None, repeat: int) -> str:
    if not s:
        return "–"
    if repeat > 1 and s["max"] != s["min"]:
        return f"{s['mean']:.0%} ({s['min']:.0%}–{s['max']:.0%})"
    return f"{s['mean']:.0%}"


def render(files: list[str], diff: bool) -> str:
    data = [json.loads(Path(f).read_text()) for f in files]
    out = ["# Eval report", ""]
    for f, d in zip(files, data):
        out.append(f"- **{_name(d, f)}**: {d['repeat']} run(s) per case, judge {'on' if d.get('judge') else 'off'}")
    out += ["", "## Scores per dimension", "",
            "Share of applicable cases that pass" + (" (mean over runs, range in brackets)" if any(d["repeat"] > 1 for d in data) else "") + ".", "",
            "| dimension | " + " | ".join(f"run {i + 1}" for i in range(len(data))) + " |",
            "|---|" + "---|" * len(data)]
    for dim in ROWS:
        out.append(f"| {dim} | " + " | ".join(_pct(d.get("dimensions", {}).get(dim), d["repeat"]) for d in data) + " |")
    out += ["", "## Cost and latency (per agent run)", "",
            "| | " + " | ".join(f"run {i + 1}" for i in range(len(data))) + " |", "|---|" + "---|" * len(data)]
    for key, fmt in [("cost_usd", "${:.4f}"), ("latency_ms", "{:,} ms"), ("p50_ms", "{:,} ms"), ("p90_ms", "{:,} ms"),
                     ("tokens", "{:,}"), ("model_calls", "{}")]:
        out.append(f"| {key} | " + " | ".join(fmt.format(d["per_run"][key]) for d in data) + " |")
    out.append("| verdicts | " + " | ".join(", ".join(f"{k} {v}" for k, v in d["counts"].items() if v) for d in data) + " |")
    out.append("| flaky cases | " + " | ".join(", ".join(d.get("flaky") or []) or "none" for d in data) + " |")
    out += ["", "## Failures by category", ""]
    for i, d in enumerate(data):
        fin = d["taxonomy"]["final"]
        out.append(f"- run {i + 1}: " + (", ".join(f"{k} {v}" for k, v in sorted(fin.items(), key=lambda x: -x[1])) or "none"))
    out += ["", "## Failed checks", ""]
    for i, d in enumerate(data):
        out.append(f"**run {i + 1}**")
        out.append("")
        bad = [c for c in d["cases"] if c["verdict"] == "FAIL" or any(v["fails"] for v in (c.get("dims") or {}).values())]
        if not bad:
            out.append("- none")
        for c in bad:
            checks = list(c["fails"]) + [f"[{k}] {f}" for k in ("path", "communication")
                                         for f in (c.get("dims") or {}).get(k, {}).get("fails", []) if f not in c["fails"]]
            out.append(f"- {c['id']} (run {c.get('run', 1)}, {c['verdict']}) {c['title']}: " + "; ".join(checks))
        out.append("")
    if diff and len(data) == 2:
        a = {(c["id"], c.get("run", 1)): c for c in data[0]["cases"]}
        b = {(c["id"], c.get("run", 1)): c for c in data[1]["cases"]}
        out += ["## Per-case changes (run 1 → run 2)", "", "| case | before | after |", "|---|---|---|"]
        changed = 0
        for k in sorted(set(a) & set(b)):
            dims_a = {x for x, v in (a[k].get("dims") or {}).items() if v["fails"]}
            dims_b = {x for x, v in (b[k].get("dims") or {}).items() if v["fails"]}
            if a[k]["verdict"] != b[k]["verdict"] or dims_a != dims_b:
                changed += 1
                out.append(f"| {k[0]} | {a[k]['verdict']} {', '.join(sorted(dims_a))} | {b[k]['verdict']} {', '.join(sorted(dims_b))} |")
        if not changed:
            out.append("| – | no change | no change |")
        out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--diff", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()
    text = render(args.files, args.diff)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n")
        print(f"Saved {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
