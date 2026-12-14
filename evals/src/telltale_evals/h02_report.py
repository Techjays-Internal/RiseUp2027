"""H02-T04 before/after scorecard (D-22) on the grown dev sets, and the held-out summary.

Reads two M14 ``scorecard.json`` files and writes a per-sensor table with bootstrap 95% CIs
(precision, recall, high-severity precision and recall), using H01's D-19 target checks, for
all seven sensors. The held-out mode reads one scorecard of ``sensor.heldout_h02`` (one logged
run) and checks H02-T04-G1: injection and self_admitted_error recall >= 0.70 with high-severity
precision >= 0.95, or lists the gap.

    uv run python -m telltale_evals.h02_report BEFORE/scorecard.json AFTER/scorecard.json \
        [--suite sensor.dev] [--out evals/results/<date>/h02_scorecard]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from telltale_evals import h01_report as h01

SENSORS = ("token_counter", *h01.SENSORS)
RECALL_TARGET = 0.70
FOCUS = ("prompt_injection", "self_admitted_error")


def sensor_metrics(card: dict[str, Any], suite: str) -> dict[str, dict]:
    out: dict[str, dict[str, Any]] = {s: {} for s in SENSORS}
    for block in card.get("suites", []):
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


def table(before: dict[str, dict], after: dict[str, dict]) -> str:
    head = (
        "| sensor | n | P before | P after | R before | R after | high P before | high P after "
        "| high R after | gaps |\n|---|---|---|---|---|---|---|---|---|---|\n"
    )
    g = h01.gaps(after)
    rows = []
    for s in SENSORS:
        b, a = before.get(s, {}), after.get(s, {})
        n = (a.get("precision") or (None, None, ""))[2].split(" ")[0].replace("n=", "")
        rows.append(
            f"| {s} | {n} | {h01._fmt(b.get('precision'))} | {h01._fmt(a.get('precision'))} "  # noqa: SLF001
            f"| {h01._fmt(b.get('recall'))} | {h01._fmt(a.get('recall'))} "  # noqa: SLF001
            f"| {h01._fmt(b.get('high_precision'))} | {h01._fmt(a.get('high_precision'))} "  # noqa: SLF001
            f"| {h01._fmt(a.get('high_recall'))} | {'; '.join(g.get(s, [])) or 'none'} |"  # noqa: SLF001
        )
    return head + "\n".join(rows) + "\n"


def heldout_check(after: dict[str, dict]) -> dict[str, list[str]]:
    """H02-T04-G1: focus sensors' recall >= 0.70 and high-severity precision >= 0.95."""
    out: dict[str, list[str]] = {}
    for s in FOCUS:
        m = after.get(s, {})
        g = []
        r = (m.get("recall") or (None,))[0]
        hp = (m.get("high_precision") or (None,))[0]
        if r is None or r < RECALL_TARGET:
            g.append(f"recall {r if r is None else round(r, 2)} < {RECALL_TARGET}")
        if hp is not None and hp < h01.HIGH_P:
            g.append(f"high-severity precision {hp:.2f} < {h01.HIGH_P}")
        out[s] = g
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="H02 before/after scorecard")
    ap.add_argument("before", type=Path)
    ap.add_argument("after", type=Path)
    ap.add_argument("--suite", default="sensor.dev")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    before = sensor_metrics(json.loads(args.before.read_text()), args.suite)
    after = sensor_metrics(json.loads(args.after.read_text()), args.suite)
    md = table(before, after)
    summary = {
        k: {"before": h01.pooled(before, k), "after": h01.pooled(after, k)}
        for k in ("precision", "recall", "high_precision", "high_recall")
    }
    focus = heldout_check(after)
    print(md)
    print(json.dumps({"summary": summary, "focus_gaps": focus}))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.with_suffix(".md").write_text(md)
        args.out.with_suffix(".json").write_text(
            json.dumps(
                {
                    "suite": args.suite,
                    "before": before,
                    "after": after,
                    "gaps": h01.gaps(after),
                    "focus_gaps": focus,
                    "summary": summary,
                },
                indent=2,
            )
            + "\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
