"""Prints the tables of EVALS.md from saved result files.

    make evals-report
    make evals-report GROUP=held

`evals/report.json` lists the result files, in groups: the arms as they
are compared, the arms weakened on purpose, each change before and
after, the held-out run. For every group this prints the scores of
each run, the cost of a case, and the passes by kind of case.

No model and no database: every number is counted again from the rows
of the result files. A row of the manifest whose files are not runs of
the same thing (arm, change, control, case set, model, mail) is
refused, so a table cannot mix two configurations under one name.

Exit code 1 when a file is missing or a row is refused.
"""

import argparse
import json
import pathlib
import statistics
import sys
from typing import Any

from utility_driven_rag_agent.gathering.application import evaluation
from utility_driven_rag_agent.gathering.domain import aspects

_ROOT = pathlib.Path(__file__).resolve().parents[2]
MANIFEST = _ROOT / "evals" / "report.json"

# What the files of one row must share to be runs of the same thing.
SAME = ("arm", "change", "control", "case_set", "model", "snapshot")
# The four quality grades, then the two checks of the path a run took.
GRADES = ("context", "sources", "conflicts", "gaps", "stop", "trajectory")
KINDS = {
    "A": "A, needs earlier mail",
    "B": "B, nothing needed",
    "C": "C, a fact was replaced",
    "D": "D, the answer is missing",
    "E": "E, two mails conflict",
}


class RowRefusedError(Exception):
    """The files of a manifest row are not runs of the same thing."""


def load(row: dict[str, Any], root: pathlib.Path = _ROOT) -> list[Any]:
    """Reads the result files of one manifest row.

    Raises:
        RowRefusedError: A file is missing, or the files differ in arm,
            change, control, case set, model or mail.
    """
    saved: list[Any] = []
    for name in row["files"]:
        path = root / name
        if not path.is_file():
            raise RowRefusedError(f"{row['name']}: {name} is missing")
        saved.append(json.loads(path.read_text("utf-8")))
    for key in SAME:
        found = {json.dumps(one.get(key)) for one in saved}
        if len(found) > 1:
            raise RowRefusedError(
                f"{row['name']}: the files differ in {key}: {sorted(found)}"
            )
    return saved


def facts(saved: dict[str, Any]) -> dict[str, Any]:
    """Counts one run again from its rows."""
    rows = saved["results"]
    tally = aspects.tally(evaluation.aspect_reports(rows))
    grades, needs = tally["aspects"], tally["needs"]
    kinds: dict[str, list[int]] = {}
    for row in rows:
        passed, cases = kinds.setdefault(row["behaviour"], [0, 0])
        kinds[row["behaviour"]] = [passed + bool(row["passed"]), cases + 1]
    return {
        "cases": len(rows),
        "passed": sum(1 for row in rows if row["passed"]),
        "crashed": sum(1 for row in rows if row["crashed"]),
        "needs": needs["needs"],
        "shown": needs["reached_the_writer"],
        "used": needs["used"],
        "used_shown": needs["used_with_its_sentence"],
        "grades": {
            name: (grades[f"{name}_passed"], grades[f"{name}_graded"])
            for name in GRADES
        },
        "kinds": kinds,
        "searches": _mean(rows, "searches_tried"),
        "model_calls": _mean(rows, "model_calls"),
        "input_tokens": _mean(rows, "input_tokens"),
        "output_tokens": _mean(rows, "output_tokens"),
        "seconds": _mean(rows, "seconds"),
        "slowest": max(row.get("seconds") or 0 for row in rows),
    }


def _mean(rows: list[dict[str, Any]], key: str) -> float:
    return statistics.mean(row.get(key) or 0 for row in rows)


def over_runs(values: list[int], of: list[int]) -> str:
    """One number per run, then what it is out of: `5, 5, 5 of 17`."""
    total = of[0] if len(set(of)) == 1 else "/".join(map(str, of))
    return f"{', '.join(map(str, values))} of {total}"


def tables(title: str, rows: list[tuple[str, list[dict[str, Any]]]]) -> str:
    """The three tables of one group, as Markdown."""
    lines = [f"## {title}", ""]
    lines += [
        "| Configuration | Cases passed | Needed evidence shown to the "
        "writer | Cited by the brief | Cited, its sentence shown | Context "
        "| Sources | Conflicts | Gaps | Stop | Trajectory |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, runs in rows:
        cells = [
            over_runs([run["passed"] for run in runs], _of(runs, "cases")),
            over_runs([run["shown"] for run in runs], _of(runs, "needs")),
            over_runs([run["used"] for run in runs], _of(runs, "needs")),
            over_runs([run["used_shown"] for run in runs], _of(runs, "needs")),
        ]
        cells += [
            over_runs(
                [run["grades"][grade][0] for run in runs],
                [run["grades"][grade][1] for run in runs],
            )
            for grade in GRADES
        ]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "One number per run. Context, sources, conflicts and gaps grade "
        "the brief. Stop and trajectory grade the path of the run. A brief "
        "can cite a needed mail from a memory note that lacks the needed "
        "sentence: the stricter column counts only a citation whose "
        "sentence the writer was shown.",
        "",
        "| Configuration | Runs | Searches a case | Model calls a case "
        "| Tokens in a case | Tokens out a case | Seconds a case "
        "| Slowest case, s | Crashed runs |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, runs in rows:
        lines.append(
            f"| {name} | {len(runs)} "
            f"| {statistics.mean(run['searches'] for run in runs):.2f} "
            f"| {statistics.mean(run['model_calls'] for run in runs):.2f} "
            f"| {statistics.mean(run['input_tokens'] for run in runs):,.0f} "
            f"| {statistics.mean(run['output_tokens'] for run in runs):,.0f} "
            f"| {statistics.mean(run['seconds'] for run in runs):.1f} "
            f"| {max(run['slowest'] for run in runs):.1f} "
            f"| {sum(run['crashed'] for run in runs)} |"
        )
    kinds: list[str] = sorted(
        {str(kind) for _, runs in rows for kind in runs[0]["kinds"]}
    )
    lines += [
        "",
        "| Configuration | "
        + " | ".join(KINDS.get(kind, kind) for kind in kinds)
        + " |",
        "|---|" + "---|" * len(kinds),
    ]
    for name, runs in rows:
        cells: list[str] = []
        for kind in kinds:
            passed = sum(run["kinds"].get(kind, [0, 0])[0] for run in runs)
            cases = sum(run["kinds"].get(kind, [0, 0])[1] for run in runs)
            cells.append(f"{passed} of {cases}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "Passes by kind of case, summed over the runs.", ""]
    return "\n".join(lines)


def _of(runs: list[dict[str, Any]], key: str) -> list[int]:
    return [run[key] for run in runs]


def main() -> None:
    """Prints the tables of every group, or of the groups asked for."""
    parser = argparse.ArgumentParser(prog="eval_report", description=__doc__)
    parser.add_argument(
        "--group",
        help="Only the groups whose title contains this text.",
    )
    arguments = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text("utf-8"))
    wanted = (arguments.group or "").lower()
    refused = 0
    for group in manifest["groups"]:
        if wanted not in group["title"].lower():
            continue
        rows: list[tuple[str, list[dict[str, Any]]]] = []
        for row in group["rows"]:
            try:
                rows.append((row["name"], [facts(one) for one in load(row)]))
            except RowRefusedError as problem:
                print(f"REFUSED {problem}")
                refused += 1
        if rows:
            print(tables(group["title"], rows))
    sys.exit(1 if refused else 0)


if __name__ == "__main__":
    main()
