"""Grades a saved results file on six separate aspects, from its traces.

    make aspects RESULTS=evals/results/<timestamp>.json

One pass or fail per case does not say why a run failed. This reads the
trace of every row again, with no model and no database, and prints for
each case the six grades of `gathering/domain/aspects.py` and what
became of each thing the case needs: used by the brief, or lost at
search, at packing, at the writer, or by the run's own stop.

Works for results of an arm of the shared pipeline. The two older
agents record no writer input, so their rows have no such grades.

Writes `evals/aspects/<results name>.json`. Exit code 1 when a row has
no trace to read.
"""

import argparse
import json
import pathlib
import sys
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import evaluation
from utility_driven_rag_agent.gathering.domain import aspects
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_OUT = _ROOT / "evals" / "aspects"
_MARK = {None: "-", True: "ok", False: "NO"}


def _in_repo(path: str) -> pathlib.Path:
    found = pathlib.Path(path)
    return found if found.is_absolute() else _ROOT / found


def _lines(report: aspects.Report, passed: bool) -> list[str]:
    marks = "  ".join(
        f"{one.aspect.value} {_MARK[one.passed]}" for one in report.aspects
    )
    lines = [f"{report.case_id:<4}  {'PASS' if passed else 'FAIL'}  {marks}"]
    for need in report.needs:
        fate = (
            f"lost at {need.lost_at.value}"
            if need.lost_at is not None
            else ("used" if need.used else "cannot tell")
        )
        lines.append(
            f"        {need.role.value} {need.message_ids[0]}: "
            f"{fate} ({need.detail})"
        )
    for grade in report.aspects:
        lines += [
            f"        [{grade.aspect.value}] {one.kind}"
            f"{'' if one.fails else ' (note)'}: {one.detail}"
            for one in grade.findings
        ]
    return lines


def main() -> None:
    """Grades every row's trace again and prints the separate grades."""
    parser = argparse.ArgumentParser(prog="aspects", description=__doc__)
    parser.add_argument("results", type=pathlib.Path)
    parser.add_argument(
        "--label",
        default="",
        help="Added to the report's file name, to keep an earlier report.",
    )
    arguments = parser.parse_args()
    config = settings.load()
    path = _in_repo(str(arguments.results))
    saved: dict[str, Any] = json.loads(path.read_text("utf-8"))
    cases = {
        case.case_id: case
        for case in agent_cli.load_cases(
            config, saved.get("case_set") or "golden"
        )
    }
    rows: list[dict[str, Any]] = []
    unread: list[str] = []
    stored = agent_cli.stored_mail(config)
    for row in saved["results"]:
        case = cases.get(row["case_id"])
        trace_path = row.get("trace_path")
        if case is None:
            unread.append(row["case_id"])
            print(f"{row['case_id']:<4}  no case to grade against")
            continue
        if row["crashed"] or not trace_path:
            # The run gave nothing to grade. Its case still needs what
            # it needs: the row stays, with none of it delivered.
            unread.append(row["case_id"])
            if not saved.get("arm"):
                print(f"{row['case_id']:<4}  an older agent: no trace")
                continue
            failed = aspects.failed(
                case,
                str(row.get("error") or "no trace was saved"),
                unreadable=row.get("failure") == evaluation.RECORD_UNREADABLE,
            )
            rows.append(
                {
                    "case_id": case.case_id,
                    "passed": False,
                    "crashed": True,
                    "aspects": {
                        one.aspect.value: one.passed for one in failed.aspects
                    },
                    "lost_at": [stage.value for stage in failed.lost_at],
                    "aspect_report": failed.model_dump(mode="json"),
                }
            )
            print("\n".join(_lines(failed, False)))
            continue
        trace = traces.Trace.model_validate_json(
            agent_cli.saved_trace(trace_path).read_text("utf-8")
        )
        again = evaluation.graded(case, trace, stored)
        report = aspects.grade(case, trace, stored)
        if report is None:
            print(f"{row['case_id']:<4}  an older agent: no writer input")
            continue
        rows.append({"case_id": case.case_id} | again)
        print("\n".join(_lines(report, again["passed"])))

    reports = evaluation.aspect_reports(rows)
    print()
    for text in evaluation.aspect_lines(rows):
        print(text)
    _OUT.mkdir(parents=True, exist_ok=True)
    out = _OUT / (
        f"{path.stem}-{arguments.label}.json" if arguments.label else path.name
    )
    out.write_text(
        json.dumps(
            {
                "results": str(path.relative_to(_ROOT)),
                "arm": saved.get("arm"),
                "case_set": saved.get("case_set"),
                "rows_graded": len(rows),
                "rows_without_a_trace": unread,
                "tally": aspects.tally(reports),
                "cases": [
                    {
                        "case_id": row["case_id"],
                        "passed": row["passed"],
                        "aspects": row["aspects"],
                        "lost_at": row["lost_at"],
                        "report": row["aspect_report"],
                    }
                    for row in rows
                ],
            },
            indent=2,
        )
        + "\n",
        "utf-8",
    )
    print(f"written {out.relative_to(_ROOT)}")
    sys.exit(1 if unread else 0)


if __name__ == "__main__":
    main()
