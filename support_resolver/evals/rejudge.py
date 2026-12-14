"""`rejudge-run`: grade a saved eval run's replies again with the current judge rubric, without running the
agent. The other graders' failures are kept as the run recorded them; only the judge's are replaced. Used to
compare runs graded under different rubric versions on the same judge."""

import argparse
import json
from pathlib import Path

from support_resolver.config import load_settings
from support_resolver.evals import run_evals as _runner
from support_resolver.evals.judge import CRITERIA, RUBRIC_VERSION, judge_reply
from support_resolver.evals.labels import RESULTS_DIR, case_runs


def rejudge_run(run_dir: Path, settings, cases_dir: Path = _runner.CASES_DIR, judge=None) -> dict:
    """Re-judge every judged run in `run_dir/summary.json`. A run that was not judged (no reply, holding
    reply) or whose new judge call fails keeps its recorded result."""
    judge = judge or judge_reply
    summary = json.loads((Path(run_dir) / "summary.json").read_text())
    inputs = {r["run_id"]: r["input"] for r in case_runs(Path(run_dir), cases_dir)}
    rows, cost, errors = [], 0.0, 0
    for case in summary["cases"]:
        kept = [f for f in case["failures"] if not f.startswith("judge ")]
        row = {"case_id": case["case_id"], "run_id": case["run_id"], "category": case.get("category", ""),
               "recorded_passed": case["passed"]}
        result = None
        if case.get("judge") is not None and case["run_id"] in inputs:
            result = judge(inputs[case["run_id"]], settings)
            cost += result.cost_usd or 0.0
        if result is None or result.verdicts is None:
            errors += result is not None
            row.update(passed=case["passed"], failures=case["failures"], rejudged=False,
                       dimensions=case.get("dimensions", {}))
        else:
            new = [f"judge {c}: {result.verdicts[c]['reason']}" for c in CRITERIA if not result.verdicts[c]["pass"]]
            failures = kept + new
            row.update(passed=not failures, failures=failures, rejudged=True,
                       dimensions=_runner.dimensions_for(failures, True))
        rows.append(row)
    passed = sum(r["passed"] for r in rows)
    return {"source_run": Path(run_dir).name, "source_rubric_version": summary.get("rubric_version"),
            "rubric_version": RUBRIC_VERSION, "judge_model": settings.judge_model, "passed": passed,
            "total": len(rows), "pass_rate": passed / len(rows) if rows else None,
            "rejudged": sum(r["rejudged"] for r in rows), "judge_errors": errors,
            "judge_cost_usd": round(cost, 4), "cases": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rejudge-run", description="Re-judge a saved eval run's replies.")
    parser.add_argument("run_dir", type=Path, help="runs/evals/<run_id> (needs its summary.json and traces)")
    parser.add_argument("--cases", type=Path, default=_runner.CASES_DIR)
    parser.add_argument("--out", type=Path, help="default evals/results/<run_id>-rejudged-<rubric>.json")
    args = parser.parse_args(argv)
    if not (args.run_dir / "summary.json").exists():
        print(f"Error: no summary.json in {args.run_dir}.")
        return 1
    report = rejudge_run(args.run_dir, load_settings(), args.cases)
    for row in report["cases"]:
        print(f"{'PASS' if row['passed'] else 'FAIL'}  {row['run_id']}  "
              + "; ".join(f[:100] for f in row["failures"]))
    print(f"Rubric {report['source_rubric_version']} -> {report['rubric_version']}: {report['passed']}/"
          f"{report['total']} passed, {report['rejudged']} re-judged, judge ${report['judge_cost_usd']:.2f}")
    out = args.out or RESULTS_DIR / f"{args.run_dir.name}-rejudged-{report['rubric_version']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Wrote {out}")
    return 0
