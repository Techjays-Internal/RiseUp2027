"""Write a stratified sample of explanations to a CSV for a HUMAN to label.

Usage: python -m evals.make_label_sheet <report.json> [--n 20] [--seed 7]
Output: evals/labels/label_sheet.csv (human columns left empty: faithful, right_reason, actionable, clear, notes).
Fill them with 1/0 (or y/n). The judge's verdicts are deliberately NOT in the sheet, to avoid anchoring.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from evals.judge import case_dir_for_row, judgeable_rows
from verdictiq.adapters.facts_json import load_expected
from verdictiq.config import REPO_ROOT

LABELS_DIR = REPO_ROOT / "evals" / "labels"
COLUMNS = ["case", "verdict", "overcharge", "expected_cause", "explanation",
           "faithful", "right_reason", "actionable", "clear", "notes"]


def stratified_sample(rows: list[dict[str, Any]], n: int = 20, seed: int = 7) -> list[dict[str, Any]]:
    """Round-robin across verdict types (non-PASS types first) so every type is represented."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[r["actual"]].append(r)
    rng = random.Random(seed)
    for g in groups.values():
        g.sort(key=lambda r: r["label"])
        rng.shuffle(g)
    order = sorted(groups, key=lambda v: (v == "PASS", v))
    out: list[dict[str, Any]] = []
    while len(out) < n and any(groups[v] for v in order):
        for v in order:
            if groups[v] and len(out) < n:
                out.append(groups[v].pop())
    return sorted(out, key=lambda r: r["label"])


def make_sheet(report: dict[str, Any], n: int = 20, seed: int = 7, out: Path | None = None) -> Path:
    sample = stratified_sample(judgeable_rows(report), n, seed)
    out = out or LABELS_DIR / "label_sheet.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:  # BOM so Excel reads UTF-8
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for r in sample:
            exp = load_expected(case_dir_for_row(r))
            w.writerow({"case": r["label"], "verdict": r["actual"], "overcharge": r["overcharge"],
                        "expected_cause": exp.cause if exp else "", "explanation": r["explanation"]})
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("report")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    report = json.loads(Path(a.report).read_text(encoding="utf-8"))
    path = make_sheet(report, a.n, a.seed)
    print(f"Wrote {path} ({a.n} requested). Label it by hand (1/0), then run evals.agreement.")


if __name__ == "__main__":
    main()
