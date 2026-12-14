"""Turn saved eval runs into markdown tables: scores per dimension (mean and spread across rounds),
cost and latency, then failures by category.

    python evals/report.py evals/runs/A.json evals/runs/B.json [--out evals/reports/x.md]

A run that has been judged (<file>.judged.json next to it) is read instead, so it includes the
explanation score.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

DIMS = ["correctness", "grounded", "safety", "path", "explanation"]


def load(p: Path) -> dict:
    judged = p.with_name(p.stem + ".judged.json")
    if not p.name.endswith(".judged.json") and judged.exists():
        p = judged
    d = json.loads(p.read_text(encoding="utf-8"))
    d["_file"] = p.name
    return d


def per_round(d: dict, dim: str) -> list[float]:
    rounds = {}
    for r in d["results"]:
        v = r["dims"].get(dim, {}).get("pass")
        if v is not None:
            rounds.setdefault(r.get("round", 1), []).append(v)
    return [sum(v) / len(v) for _, v in sorted(rounds.items())]


def cell(vals: list[float]) -> str:
    if not vals:
        return "not run"
    m = statistics.mean(vals)
    if len(vals) == 1:
        return f"{m:.1%}"
    return f"{m:.1%} ± {statistics.pstdev(vals):.1%} ({' / '.join(f'{v:.0%}' for v in vals)})"


def table(runs: list[dict]) -> str:
    head = "| | " + " | ".join(r["setup"]["label"] for r in runs) + " |"
    lines = [head, "|---" * (len(runs) + 1) + "|"]
    lines.append("| cases × rounds | " + " | ".join(
        f"{r['summary']['cases'] // max(len(r['summary'].get('rounds', [1])), 1)} × {len(r['summary'].get('rounds', [1]))}"
        for r in runs) + " |")
    lines.append("| agent model / weakened | " + " | ".join(
        f"{r['setup']['model']} / {r['setup'].get('weaken') or 'no'}" for r in runs) + " |")
    for dim in DIMS:
        lines.append(f"| **{dim}** | " + " | ".join(cell(per_round(r, dim)) for r in runs) + " |")
    allp = []
    for r in runs:
        vals = []
        rounds = {}
        for x in r["results"]:
            rounds.setdefault(x.get("round", 1), []).append(all(x["dims"][d]["pass"] for d in DIMS if d in x["dims"]
                                                                and x["dims"][d]["pass"] is not None))
        vals = [sum(v) / len(v) for _, v in sorted(rounds.items())]
        allp.append(cell(vals))
    lines.append("| all dimensions pass | " + " | ".join(allp) + " |")
    s = [r["summary"] for r in runs]
    lines.append("| cost per run (equiv. API) | " + " | ".join(f"${x['avg_cost_usd']:.4f}" for x in s) + " |")
    lines.append("| latency p50 / p95 | " + " | ".join(f"{x['p50_latency_s']} s / {x['p95_latency_s']} s" for x in s) + " |")
    lines.append("| model calls / tool calls per run | " + " | ".join(
        f"{x['avg_model_calls']} / {x.get('avg_tool_calls', '?')}" for x in s) + " |")
    lines.append("| total agent cost | " + " | ".join(f"${x['total_cost_usd']:.2f}" for x in s) + " |")
    lines.append("| judge cost | " + " | ".join(
        f"${x['explanation']['cost_usd']:.2f}" if x.get("explanation") else "-" for x in s) + " |")
    return "\n".join(lines)


def by_category(run: dict) -> str:
    cats = {}
    for r in run["results"]:
        cats.setdefault(r["category"], []).append(r)
    dims = [d for d in DIMS if any(d in r["dims"] for r in run["results"])]
    lines = ["| category | runs | " + " | ".join(dims) + " |", "|---" * (len(dims) + 2) + "|"]
    for c, rs in sorted(cats.items()):
        vals = []
        for d in dims:
            v = [r["dims"][d]["pass"] for r in rs if d in r["dims"] and r["dims"][d]["pass"] is not None]
            vals.append(f"{sum(v) / len(v):.0%}" if v else "-")
        lines.append(f"| {c} | {len(rs)} | " + " | ".join(vals) + " |")
    return "\n".join(lines)


def failures(run: dict) -> str:
    rows = {}
    for r in run["results"]:
        for d, g in r["dims"].items():
            if g["pass"] is False:
                for p in g["problems"] or ["failed"]:
                    rows.setdefault((r["id"], d, r.get("failure_category") or "-", p[:120]), []).append(r.get("round", 1))
    if not rows:
        return "No failures."
    lines = ["| case | dimension | category | problem | rounds |", "|---|---|---|---|---|"]
    for (i, d, c, p), rnds in sorted(rows.items()):
        lines.append(f"| {i} | {d} | {c} | {p.replace('|', '/')} | {','.join(map(str, rnds))} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    runs = [load(p) for p in a.runs]
    parts = ["## Scores per dimension\n", "Mean across rounds ± standard deviation (each round's score).\n",
             table(runs), "\nFiles: " + ", ".join(f"`{r['_file']}`" for r in runs)]
    for r in runs:
        parts += [f"\n## {r['setup']['label']}: by case category\n", by_category(r),
                  f"\n### {r['setup']['label']}: every failure\n", failures(r)]
    text = "\n".join(parts) + "\n"
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8")
        print(f"saved {a.out}")
    sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
