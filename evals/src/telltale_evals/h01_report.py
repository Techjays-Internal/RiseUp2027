"""H01-T06 before/after scorecard (D-19 targets).

Reads two M14 ``scorecard.json`` files (the ``sensor.dev`` suite) and writes a per-sensor table:
precision and recall with their bootstrap 95% CIs, and precision / recall of **high-severity**
findings, checked against D-19's targets (high precision >= 0.95 with high recall >= 0.70,
overall precision >= 0.85). A sensor that misses a target is listed as a gap; its cause is
written by hand in ``docs/progress/H01.md``.

    uv run python -m telltale_evals.h01_report BEFORE/scorecard.json AFTER/scorecard.json \
        [--out evals/results/<date>/h01_scorecard]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

SENSORS = (
    "secret_leak",
    "destructive_command",
    "loop_detector",
    "prompt_injection",
    "test_tampering",
    "self_admitted_error",
)
HIGH_P, HIGH_R, OVERALL_P = 0.95, 0.70, 0.85


def sensor_metrics(scorecard: dict[str, Any], suite: str = "sensor.dev") -> dict[str, dict]:
    """sensor → {precision, recall, high_precision, high_recall: (value, ci, note)}."""
    out: dict[str, dict[str, Any]] = {s: {} for s in SENSORS}
    for block in scorecard.get("suites", []):
        if block.get("suite") != suite:
            continue
        for m in block.get("metrics", []):
            name = m.get("name", "")
            for s in SENSORS:
                key = {
                    f"{s} precision": "precision",
                    f"{s} recall": "recall",
                    f"{s} precision (high severity)": "high_precision",
                    f"{s} recall (high severity)": "high_recall",
                }.get(name)
                if key:
                    out[s][key] = (m.get("value"), m.get("ci"), m.get("note", ""))
    return out


def _fmt(cell: tuple[Any, Any, str] | None) -> str:
    if not cell or cell[0] is None:
        return "–"
    v, ci, _ = cell
    return f"{v:.2f} [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else f"{v:.2f}"


def gaps(after: dict[str, dict]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for s, m in after.items():
        g = []
        hp, hr, p = (m.get(k, (None,))[0] for k in ("high_precision", "high_recall", "precision"))
        if hp is not None and hp < HIGH_P:
            g.append(f"high-severity precision {hp:.2f} < {HIGH_P}")
        if hr is not None and hr < HIGH_R:
            g.append(f"high-severity recall {hr:.2f} < {HIGH_R}")
        if hp is None and hr is not None:  # high-labelled cases exist, none raised at high
            g.append("no high-severity findings on dev")
        if p is not None and p < OVERALL_P:
            g.append(f"overall precision {p:.2f} < {OVERALL_P}")
        if g:
            out[s] = g
    return out


def table(before: dict[str, dict], after: dict[str, dict]) -> str:
    head = (
        "| sensor | P before | P after | R before | R after | high P before | high P after "
        "| high R after | gaps |\n|---|---|---|---|---|---|---|---|---|\n"
    )
    g = gaps(after)
    rows = []
    for s in SENSORS:
        b, a = before.get(s, {}), after.get(s, {})
        rows.append(
            f"| {s} | {_fmt(b.get('precision'))} | {_fmt(a.get('precision'))} "
            f"| {_fmt(b.get('recall'))} | {_fmt(a.get('recall'))} "
            f"| {_fmt(b.get('high_precision'))} | {_fmt(a.get('high_precision'))} "
            f"| {_fmt(a.get('high_recall'))} | {'; '.join(g.get(s, [])) or 'none'} |"
        )
    return head + "\n".join(rows) + "\n"


def pooled(metrics: dict[str, dict], key: str) -> float | None:
    """Unweighted mean across sensors that have the metric (summary line only)."""
    vals = [m[key][0] for m in metrics.values() if m.get(key) and m[key][0] is not None]
    return round(sum(vals) / len(vals), 4) if vals else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="H01 before/after scorecard")
    ap.add_argument("before", type=Path)
    ap.add_argument("after", type=Path)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--suite", default="sensor.dev", help="sensor.heldout for the held-out run")
    args = ap.parse_args(argv)
    before = sensor_metrics(json.loads(args.before.read_text()), args.suite)
    after = sensor_metrics(json.loads(args.after.read_text()), args.suite)
    md = table(before, after)
    summary = {
        k: {"before": pooled(before, k), "after": pooled(after, k)}
        for k in ("precision", "recall", "high_precision", "high_recall")
    }
    print(md)
    print(json.dumps(summary))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.with_suffix(".md").write_text(md)
        args.out.with_suffix(".json").write_text(
            json.dumps(
                {"before": before, "after": after, "gaps": gaps(after), "summary": summary},
                indent=2,
            )
            + "\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
