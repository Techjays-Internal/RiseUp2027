"""Reports from saved scores (no LLM calls).

    uv run python evals/report.py baseline change1 change2            # before/after table → results/progress.md
    uv run python evals/report.py --out weakened baseline weak-search # each one against the first
"""

import json
import sys
from collections import Counter
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from evals.graders import DIMENSIONS

RESULTS = ROOT / "evals" / "results"


def spread(values: list[float], fmt: str = "{:.0%}") -> str:
    """mean (lowest–highest) over the runs."""
    mean = fmt.format(sum(values) / len(values))
    return mean if len(values) == 1 else f"{mean} ({fmt.format(min(values))}–{fmt.format(max(values))})"


def stats(runs: list[list[dict]]) -> dict:
    """Scores for a set of runs. A case passes a dimension when none of its checks in that dimension failed."""
    share = lambda run, ok: sum(ok(c) for c in run) / len(run)
    lat = sorted(c["latency_ms"] / c["n_turns"] for run in runs for c in run)
    turns = sum(c["n_turns"] for run in runs for c in run)
    passes = Counter(c["id"] for run in runs for c in run if c["passed"])
    ids = [c["id"] for c in runs[0]]
    return {
        "runs": len(runs), "cases": len(ids),
        "pass": [share(r, lambda c: c["passed"]) for r in runs],
        **{d: [share(r, lambda c, d=d: all(f[0] != d for f in c["fails"])) for r in runs] for d in DIMENSIONS},
        "categories": {k: round(n / len(runs), 1) for k, n in
                       Counter(k for r in runs for c in r for k in c["categories"]).most_common()},
        "cost_case": sum(c["cost"] for r in runs for c in r) / sum(map(len, runs)),
        "cost_run": sum(c["cost"] for r in runs for c in r) / len(runs),
        "tokens_run": round(sum(c["tokens"] for r in runs for c in r) / len(runs)),
        "latency_turn": sum(c["latency_ms"] for r in runs for c in r) / turns / 1000,
        "latency_p95": lat[min(len(lat) - 1, int(len(lat) * .95))] / 1000,
        "passes": {i: passes[i] for i in ids}, "unjudged": sum(not c["judged"] for r in runs for c in r),
    }


def write(name: str, runs: list[list[dict]]) -> str:
    """results/<name>.md. Returns a one-paragraph headline."""
    s = stats(runs)
    flaky = [i for i, n in s["passes"].items() if 0 < n < s["runs"]]
    headline = (f"{name}: {spread(s['pass'])} of {s['cases']} cases pass every check · {s['runs']} run(s) · "
                + " · ".join(f"{d} {spread(s[d])}" for d in DIMENSIONS)
                + f" · ${s['cost_case']:.4f}/case · {s['latency_turn']:.1f} s/turn")
    lines = [f"# Eval report: {name}", "", (f"{s['cases']} cases × {s['runs']} run(s). Scores are the mean over runs, with the lowest "
             "and highest run in brackets. Cost is an estimate at list price, agent only."), "",
             "| Dimension | Cases passing |", "|---|---|", f"| **All checks** | **{spread(s['pass'])}** |"]
    lines += [f"| {d} | {spread(s[d])} |" for d in DIMENSIONS]
    lines += ["", f"Cost ${s['cost_case']:.4f} per case, ${s['cost_run']:.3f} per run ({s['tokens_run']:,} tokens) · latency "
              f"{s['latency_turn']:.1f} s per turn (p95 {s['latency_p95']:.1f} s)"
              + (f" · {s['unjudged']} conversations without a judge verdict" if s["unjudged"] else ""), "",
              "Failed cases per run by category: " + (", ".join(f"{k} {v}" for k, v in s["categories"].items()) or "none"), "",
              f"Cases that pass in some runs and fail in others: {', '.join(f'`{i}`' for i in flaky) or 'none'}", "",
              "| Case | Passed | Failed checks (all runs) |", "|---|---|---|"]
    for i, n in s["passes"].items():
        fails = Counter(f"[{f[0]}] {f[1]}" for r in runs for c in r if c["id"] == i for f in c["fails"])
        text = "<br>".join(f"{m.replace('|', '/')[:220]}" + (f" ×{k}" if k > 1 else "") for m, k in fails.items())
        lines.append(f"| `{i}` | {n}/{s['runs']} | {text} |")
    (RESULTS / f"{name}.md").write_text("\n".join(lines) + "\n")
    return headline


def load(name: str) -> list[list[dict]]:
    return [json.loads(p.read_text()) for p in sorted(RESULTS.glob(f"{name}-r[0-9].json"))]


def compare(names: list[str], to_first: bool = False) -> str:
    """Before/after table, plus what got better and worse: cases whose pass rate moved, per pair of columns."""
    s = {n: stats(load(n)) for n in names}
    row = lambda label, get: f"| {label} | " + " | ".join(get(s[n]) for n in names) + " |"
    lines = ["| | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|", row("runs", lambda x: str(x["runs"])),
             row("**all checks**", lambda x: f"**{spread(x['pass'])}**")]
    lines += [row(d, lambda x, d=d: spread(x[d])) for d in DIMENSIONS]
    lines += [row("cost / case", lambda x: f"${x['cost_case']:.4f}"), row("latency / turn", lambda x: f"{x['latency_turn']:.1f} s")]
    cats = sorted({c for x in s.values() for c in x["categories"]})
    lines += [row(f"failed: {c}", lambda x, c=c: str(x["categories"].get(c, 0))) for c in cats]
    for before, after in ([(names[0], n) for n in names[1:]] if to_first else pairwise(names)):
        rate = lambda n, i: s[n]["passes"][i] / s[n]["runs"]
        moved = {i: (rate(before, i), rate(after, i)) for i in s[before]["passes"] if i in s[after]["passes"]}
        better = [f"`{i}` {a:.0%}→{b:.0%}" for i, (a, b) in moved.items() if b > a]
        worse = [f"`{i}` {a:.0%}→{b:.0%}" for i, (a, b) in moved.items() if b < a]
        lines += ["", f"**{before} → {after}**", "", f"- better: {', '.join(better) or 'none'}",
                  f"- worse (regression check): {', '.join(worse) or 'none'}"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    args = sys.argv[1:]
    out = args[1] if args[0] == "--out" else "progress"
    table = compare(args[2:], to_first=True) if args[0] == "--out" else compare(args)
    (RESULTS / f"{out}.md").write_text(f"# Compare: {out} (dev set)\n\nScores: mean over runs (lowest–highest). "
                                       "Failure rows are failed cases per run.\n\n" + table)
    print(table)
