"""Judge every explanation in a run_evals report.

Usage: python -m evals.run_judge <report.json> [--llm mock|subapi]
Writes evals/reports/judge_<report stem>.json; prints pass rate per criterion and the judge cost.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from evals.judge import CRITERIA, DEFAULT_RUBRIC, RUBRICS, judge_row, judgeable_rows
from verdictiq.config import REPO_ROOT, get_settings
from verdictiq.llm import make_llm

REPORTS_DIR = REPO_ROOT / "evals" / "reports"


def run_judge(report: dict[str, Any], llm, stem: str, rubric: str = DEFAULT_RUBRIC) -> dict[str, Any]:
    results = []
    for row in judgeable_rows(report):
        res = judge_row(llm, row, rubric)
        results.append({"case": row["label"], "verdict": row["actual"], **res.model_dump()})
    scored = [r for r in results if not r["parse_error"]]
    n = len(scored) or 1
    summary = {"judged": len(results), "parse_errors": len(results) - len(scored),
               **{f"{c}_pass_rate": round(sum(r[c] for r in scored) / n, 3) for c in CRITERIA},
               "overall_pass_rate": round(sum(r["overall"] for r in scored) / n, 3),
               "judge_cost_usd": round(sum(r["cost_usd"] for r in results), 4),
               "judge_tokens": sum(r["tokens_in"] + r["tokens_out"] for r in results)}
    out = {"source_report": stem, "rubric": rubric, "judge": "mock" if getattr(llm, "is_mock", False) else "llm",
           "summary": summary, "results": results}
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"judge_{rubric}_{stem}.json"
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    out["path"] = str(path)
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("report")
    ap.add_argument("--llm", choices=["mock", "subapi"], default=None)
    ap.add_argument("--rubric", choices=sorted(RUBRICS), default=DEFAULT_RUBRIC)
    a = ap.parse_args(argv)
    llm = make_llm(get_settings(a.llm))
    if hasattr(llm, "ping"):
        llm.ping()
    p = Path(a.report)
    out = run_judge(json.loads(p.read_text(encoding="utf-8")), llm, p.stem, a.rubric)
    if out["judge"] == "mock":
        print("NOTE: mock heuristic judge - not a real judgement; use --llm subapi for real numbers.")
    for k, v in out["summary"].items():
        print(f"{k:24} {v:.1%}" if k.endswith("rate") else f"{k:24} {v}")
    print(f"Wrote {out['path']}")


if __name__ == "__main__":
    main()
