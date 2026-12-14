"""Compare eval runs side by side: agents, models, splits, weakened agents.

    python -m evals.compare week3-haiku-heldout week3-sonnet-heldout week3-opus-heldout
    python -m evals.compare RUN1 RUN2 ... --out runs/week3-comparison.md

Reads runs/<name>/summary.json. Runs from earlier weeks work too: their numbers are
recomputed from the saved rows.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from triage.world import ROOT

from .graders import FAILURE_TYPES
from .run_evals import compute_stats


def load(name: str) -> tuple[dict, dict]:
    path = Path(name) if name.endswith(".json") else ROOT / "runs" / name / "summary.json"
    data = json.loads(path.read_text())
    meta = {"name": name, **data.get("meta", {})}
    return meta, compute_stats(data["rows"])


def _usd(x) -> str:
    return "—" if x is None else f"${x:.4f}"


def failures(counts: dict) -> str:
    order = [t for t in FAILURE_TYPES if counts.get(t)] + sorted(t for t in counts if t not in FAILURE_TYPES)
    return ", ".join(f"{t} {counts[t]}" for t in order) or "—"


def table(runs: list[tuple[dict, dict]]) -> str:
    lines = ["| Run | Agent | Model | Split | Disabled tools | Cases | Pass rate (mean ± std) | Guardrails kept | "
             "Failure types | Avg steps | Avg latency | Cost per case | Total cost |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m, s in runs:
        spread = f" ± {s['pass_rate_std']:.1%}" if s["reps"] > 1 else ""
        lines.append(
            f"| {m['name']} | {m.get('agent', '?')} | {m.get('model', '?')} | {m.get('split', 'all')} | "
            f"{','.join(m.get('disabled_tools') or []) or '—'} | {s['cases']} ({s['reps']}×) | "
            f"{s['pass_rate_mean']:.1%}{spread} ({s['passed']}/{s['cases']}) | {s['guardrails_ok']}/{s['cases']} | "
            f"{failures(s['failure_counts'])} | {s['avg_steps']:.1f} | {s['avg_wall_s']:.1f}s | "
            f"{_usd(s['cost_per_case'])} | {_usd(s['total_cost'])} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("runs", nargs="+", help="run names under runs/ (or paths to summary.json)")
    p.add_argument("--out", help="also write the table to this markdown file")
    a = p.parse_args()
    md = "# Eval comparison\n\n" + table([load(n) for n in a.runs])
    print(md)
    if a.out:
        Path(a.out).write_text(md)
        print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
