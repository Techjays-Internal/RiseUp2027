"""Checks a saved results file against the traces its rows point to.

    make reconcile RESULTS=evals/results/<timestamp>.json

Every case of the set must have one row. Each row is built again from
its saved trace with the present code, with no model and no database,
and compared: pass or fail, the stop reason, what was shown to the
writer and how much of what the case needs was found and shown. A row
of a run whose writer was never called must hold no shown mail.

A run that crashed keeps its row and its case: the case still needs
its evidence, and none of it was delivered.

Prints one line per case and the totals, writes
`evals/reconcile/<results name>.json`, and ends with exit code 1 when
anything differs or a case is missing. With `--label`, the report goes
to `<results name>-<label>.json`, so that an earlier one is kept.
"""

import argparse
import json
import pathlib
import sys
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import evaluation
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_OUT = _ROOT / "evals" / "reconcile"
# What a row says about the run and its evidence. Times and token counts
# are copied from the trace and are not compared.
COMPARED = (
    "passed",
    "stop_reason",
    "model_calls",
    "tool_calls",
    "cited_ids",
    "shown_ids",
    "critical_groups",
    "critical_groups_found",
    "critical_groups_shown",
    "critical_groups_quote_shown",
    "writer_input_sha256",
)
# Counted since arm B. A results file from before has no such fields,
# and is compared on the rest.
COMPARED_IF_SAVED = (
    "memory_snapshot",
    "memory_claims_shown",
    "memory_source_ids",
    "critical_groups_in_memory",
    "critical_groups_delivered",
)


def _in_repo(path: str) -> pathlib.Path:
    found = pathlib.Path(path)
    return found if found.is_absolute() else _ROOT / found


def main() -> None:
    """Rebuilds every row from its trace and prints what differs."""
    parser = argparse.ArgumentParser(prog="reconcile", description=__doc__)
    parser.add_argument("results", type=pathlib.Path)
    parser.add_argument(
        "--label",
        default="",
        help="Added to the report's file name, to keep an earlier report.",
    )
    parser.add_argument(
        "--pack",
        action="store_true",
        help=(
            "When every row rebuilds: keep a packed copy of each trace "
            "under evals/traces/, so that a copy of the repo has them."
        ),
    )
    arguments = parser.parse_args()
    config = settings.load()
    path = _in_repo(str(arguments.results))
    saved: dict[str, Any] = json.loads(path.read_text("utf-8"))
    cases = agent_cli.load_cases(config, saved.get("case_set") or "golden")
    rows = {row["case_id"]: row for row in saved["results"]}
    stored = agent_cli.stored_mail(config)

    problems: list[str] = []
    missing = [case.case_id for case in cases if case.case_id not in rows]
    problems += [f"{one}: the set has this case and no row" for one in missing]
    if len(saved["results"]) != len(rows):
        problems.append("a case has more than one row")
    table: list[dict[str, Any]] = []
    for case in cases:
        row = rows.get(case.case_id)
        if row is None:
            continue
        needs = bool(case.critical_groups or case.critical_ids)
        if row["crashed"]:
            # Nothing to build again. The case stays in the totals,
            # with nothing found, shown or delivered.
            table.append(
                {
                    "case_id": case.case_id,
                    "crashed": True,
                    "failure": row.get("failure", "run_failed"),
                    "passed": False,
                    "needs_evidence": needs,
                    "found": 0,
                    "shown": 0,
                    "sentence_shown": 0,
                    "sentence_in_memory": 0,
                    "delivered": 0,
                }
            )
            print(f"{case.case_id:<4}  crashed: {row['error']}")
            continue
        trace = traces.Trace.model_validate_json(
            agent_cli.saved_trace(row["trace_path"]).read_text("utf-8")
        )
        again = evaluation.graded(case, trace, stored)
        differs = [
            f"{case.case_id}: {name} is {row.get(name)!r} in the results "
            f"and {again[name]!r} from the trace"
            for name in (
                *COMPARED,
                *(one for one in COMPARED_IF_SAVED if one in row),
            )
            if name in again and row.get(name) != again[name]
        ]
        if "arm" in again and not again["writer_called"]:
            differs += [
                f"{case.case_id}: the writer was not called and the row "
                f"credits {name} = {row[name]!r}"
                for name in ("shown_ids", "critical_groups_shown")
                if row.get(name)
            ]
        problems += differs
        table.append(
            {
                "case_id": case.case_id,
                "crashed": False,
                "passed": again["passed"],
                "stop_reason": again["stop_reason"],
                "needs_evidence": needs,
                "writer_called": again.get("writer_called"),
                "groups": again.get("critical_groups"),
                "found": again.get("critical_groups_found"),
                "shown": again.get("critical_groups_shown"),
                "sentence_shown": again.get("critical_groups_quote_shown"),
                "sentence_in_memory": again.get("critical_groups_in_memory"),
                "delivered": again.get("critical_groups_delivered"),
                "same_as_saved": not differs,
            }
        )
        print(
            f"{case.case_id:<4}  {'PASS' if again['passed'] else 'FAIL'}  "
            f"{again['stop_reason']:<9}"
            + (
                f"  writer called {again['writer_called']!s:<5}  needed "
                f"groups {again['critical_groups']}: found "
                f"{again['critical_groups_found']}, shown "
                f"{again['critical_groups_shown']}, sentence shown "
                f"{again['critical_groups_quote_shown']}, in a memory "
                f"claim {again['critical_groups_in_memory']}"
                if "arm" in again
                else ""
            )
            + ("" if not differs else "  DIFFERS")
        )

    ran = [one for one in table if not one["crashed"]]
    # Every case that needs evidence, the ones whose run crashed too.
    needing = [one for one in table if one["needs_evidence"]]
    totals = {
        "cases_in_set": len(cases),
        "rows": len(saved["results"]),
        "crashed": len(table) - len(ran),
        "passed": sum(1 for one in ran if one["passed"]),
        "stopped_early": sum(
            1 for one in ran if one["stop_reason"] != "finished"
        ),
        "writer_not_called": sum(
            1 for one in ran if one["writer_called"] is False
        ),
        "cases_needing_evidence": len(needing),
        "with_a_needed_mail_found": sum(1 for one in needing if one["found"]),
        "with_a_needed_mail_shown": sum(1 for one in needing if one["shown"]),
        "with_a_needed_sentence_shown": sum(
            1 for one in needing if one["sentence_shown"]
        ),
        "with_a_needed_sentence_in_memory": sum(
            1 for one in needing if one["sentence_in_memory"]
        ),
        "with_a_needed_sentence_either_way": sum(
            1 for one in needing if one["delivered"]
        ),
    }
    if totals["passed"] != saved["passed"]:
        problems.append(
            f"the results say {saved['passed']} passed, the traces give "
            f"{totals['passed']}"
        )
    report = {
        "results": str(path.relative_to(_ROOT)),
        "totals": totals,
        "cases": table,
        "problems": problems,
        "passed": not problems,
    }
    _OUT.mkdir(parents=True, exist_ok=True)
    out = _OUT / (
        f"{path.stem}-{arguments.label}.json" if arguments.label else path.name
    )
    out.write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    print()
    for name, value in totals.items():
        print(f"{name:<30} {value}")
    for problem in problems:
        print(f"PROBLEM  {problem}")
    print(f"{'OK' if not problems else 'FAIL'}  {out.relative_to(_ROOT)}")
    if arguments.pack and not problems:
        packed = [
            agent_cli.pack_trace(row["trace_path"])
            for row in saved["results"]
            if row.get("trace_path")
        ]
        kept = sum(1 for one in packed if one is not None)
        print(f"packed {kept} traces under {agent_cli.PACKED_TRACES}/")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
