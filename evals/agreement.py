"""Agreement between a human-labelled sheet and the judge.

Usage: python -m evals.agreement <human_labels.csv> <judge_results.json>
Per criterion and overall (all four must pass): % agreement and Cohen's kappa. Prints and writes
evals/reports/judge_agreement_<timestamp>.md. Target: >=80% overall agreement and kappa >=0.6.
Cases are matched on the `case` column; unlabelled rows and judge parse errors are excluded (and counted).
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from evals.judge import CRITERIA
from verdictiq.config import REPO_ROOT

REPORTS_DIR = REPO_ROOT / "evals" / "reports"
TARGET_AGREEMENT, TARGET_KAPPA = 0.80, 0.60
_TRUE, _FALSE = {"1", "y", "yes", "true", "pass", "t"}, {"0", "n", "no", "false", "fail", "f"}


def parse_bool(v: str | None) -> bool | None:
    s = (v or "").strip().lower()
    return True if s in _TRUE else False if s in _FALSE else None


def agreement(a: list[bool], b: list[bool]) -> float:
    return sum(x == y for x, y in zip(a, b)) / len(a) if a else 0.0


def cohens_kappa(a: list[bool], b: list[bool]) -> float:
    """Cohen's kappa for two binary raters. If chance agreement is 1 (both constant), returns 1.0 when they
    agree fully and 0.0 otherwise."""
    n = len(a)
    if n == 0:
        return 0.0
    po = agreement(a, b)
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1 - pe)


def load_human(path: Path) -> dict[str, dict[str, bool]]:
    out: dict[str, dict[str, bool]] = {}
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            vals = {c: parse_bool(row.get(c)) for c in CRITERIA}
            if all(v is not None for v in vals.values()):
                out[row["case"]] = {**vals, "overall": all(vals.values())}
    return out


def compare(human: dict[str, dict[str, bool]], judge: dict[str, Any]) -> dict[str, Any]:
    by_case = {r["case"]: r for r in judge["results"]}
    cases = [c for c in human if c in by_case and not by_case[c]["parse_error"]]
    stats: dict[str, Any] = {}
    for crit in (*CRITERIA, "overall"):
        h = [human[c][crit] for c in cases]
        j = [bool(by_case[c][crit]) for c in cases]
        stats[crit] = {"agreement": agreement(h, j), "kappa": cohens_kappa(h, j), "n": len(cases),
                       "human_pass_rate": sum(h) / len(h) if h else 0.0, "judge_pass_rate": sum(j) / len(j) if j else 0.0}
    disagreements = [c for c in cases if human[c]["overall"] != bool(by_case[c]["overall"])]
    return {"n": len(cases), "labelled": len(human), "skipped": len(human) - len(cases), "stats": stats,
            "disagreements": disagreements, "judge": judge.get("judge", "?"),
            "ok": stats["overall"]["agreement"] >= TARGET_AGREEMENT and stats["overall"]["kappa"] >= TARGET_KAPPA}


def to_markdown(res: dict[str, Any], labels: str, judge_file: str) -> str:
    L = [f"# Judge agreement ({datetime.now():%Y-%m-%d %H:%M})", "",
         f"Human labels: `{labels}`; judge results: `{judge_file}` (judge: {res['judge']}).",
         f"Cases compared: {res['n']} (labelled {res['labelled']}, skipped {res['skipped']}).",
         f"Target: overall agreement >= {TARGET_AGREEMENT:.0%} and kappa >= {TARGET_KAPPA}. "
         f"Result: **{'MET' if res['ok'] else 'NOT MET'}**.", "",
         "| criterion | agreement | Cohen's kappa | human pass rate | judge pass rate |", "|---|---|---|---|---|"]
    L += [f"| {c} | {s['agreement']:.1%} | {s['kappa']:.2f} | {s['human_pass_rate']:.1%} | {s['judge_pass_rate']:.1%} |"
          for c, s in res["stats"].items()]
    L += ["", "Overall = all four criteria pass.", "", "Overall disagreements: "
          + (", ".join(res["disagreements"]) or "none")]
    if res["judge"] == "mock":
        L += ["", "WARNING: judge was the mock heuristic; this number says nothing about the real judge."]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("human_labels")
    ap.add_argument("judge_results")
    a = ap.parse_args(argv)
    res = compare(load_human(Path(a.human_labels)), json.loads(Path(a.judge_results).read_text(encoding="utf-8")))
    md = to_markdown(res, a.human_labels, a.judge_results)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"judge_agreement_{datetime.now():%Y%m%d-%H%M%S}.md"
    path.write_text(md, encoding="utf-8")
    print(md)
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
