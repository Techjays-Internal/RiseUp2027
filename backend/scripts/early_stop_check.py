"""Shows on real mail that a stopped run earns nothing and stays counted.

    make early-stops

Runs arm A on development cases in three ways: under the common limits,
with a context too small for the writer's input, and with no search
allowed. The model writes only in the first way: the other two stop
before the writer is called.

A stopped run must give a row like any other, with its stop reason,
no shown mail, no shown sentence, no citation, and a failed case. The
brief that code writes for a stopped run holds one gap and no evidence.
Graded as a brief it would pass a case that expects a gap (D1), and
with no search a case that needs no lookup (B1). So those two are here
next to two cases whose needed mail arm A does show (C2, E2).

Three parts:

1. The four cases in each of the three ways.
2. Stopped and normal runs in one set, in turn: the case after a
   stopped one must run as usual.
3. All 17 development cases under each of the two stops: 17 rows, no
   pass. The model is never called in this part.

Ends with exit code 1 when one of that does not hold. Writes the rows
to `evals/checkpoints/early-stops.json`.
"""

import asyncio
import json
import os
import pathlib
import sys
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import evaluation
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import trace_files
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_OUT = _ROOT / "evals" / "checkpoints" / "early-stops.json"
# Arm A shows the needed mail of these two under the common limits.
SHOWN = ("C2", "E2")
# The brief code writes for a stopped run satisfies what these two check.
FALLBACK_PASSES = ("B1", "D1")
CASES = (*FALLBACK_PASSES, *SHOWN)
COMMON = "common limits"
STOPS: dict[str, dict[str, Any]] = {
    "context too small for the writer": {
        "contexts": budgets.ContextLimits(default=1600)
    },
    "no search allowed": {"ceilings": budgets.Ceilings(retrieval_requests=0)},
}
KEPT = (
    "case_id",
    "passed",
    "brief_checks_passed",
    "crashed",
    "stop_reason",
    "refused",
    "searches_tried",
    "model_calls",
    "writer_called",
    "packed_ids",
    "shown_ids",
    "cited_ids",
    "critical_groups",
    "critical_groups_found",
    "critical_groups_shown",
    "critical_groups_quote_shown",
    "evidence_tokens_delivered",
    "trace_path",
)


class _InTurn:
    """Sends the named cases to a stopped service, the others to a sound one."""

    def __init__(
        self,
        stopped: evaluation.Runner,
        sound: evaluation.Runner,
        stopped_triggers: set[str],
    ) -> None:
        self._stopped = stopped
        self._sound = sound
        self._stopped_triggers = stopped_triggers

    async def run(
        self,
        trigger: str,
        *,
        goal: str | None = None,
        as_of: str | None = None,
    ) -> gathering_service.GatheringResult:
        service = (
            self._stopped if trigger in self._stopped_triggers else self._sound
        )
        return await service.run(trigger, goal=goal, as_of=as_of)


def _stopped_problem(row: dict[str, Any]) -> str | None:
    """What is wrong with the row of a run that had to stop, if anything."""
    if row["crashed"]:
        return "the run crashed"
    if row["stop_reason"] != "budget" or row["writer_called"]:
        return "the run was not stopped"
    if (
        row["shown_ids"]
        or row["cited_ids"]
        or row["critical_groups_shown"]
        or row["critical_groups_quote_shown"]
        or row["evidence_tokens_delivered"]
    ):
        return "a stopped run was given credit for evidence"
    if row["passed"]:
        return "a stopped run passed its case"
    return None


def _sound_problem(row: dict[str, Any]) -> str | None:
    if row["crashed"]:
        return "the run crashed"
    if not row["writer_called"] or row["stop_reason"] != "finished":
        return "the run did not finish"
    if row["case_id"] in SHOWN and not row["critical_groups_shown"]:
        return "the needed mail was not shown"
    return None


def _kept(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{name: row.get(name) for name in KEPT} for row in rows]


def _told(title: str, rows: list[dict[str, Any]]) -> None:
    print(title)
    for row in rows:
        print("  " + evaluation.line(row).replace("\n", "\n  "))


async def _run() -> bool:
    config = settings.load()
    every = agent_cli.load_cases(config)
    by_id = {case.case_id: case for case in every}
    cases: list[grading.Case] = [by_id[case_id] for case_id in CASES]
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    sink = trace_files.FileTraceSink(agent_cli.in_repo(config.runs_dir))
    top = budgets.Ceilings()

    def service(**limits: Any) -> gathering_service.GatheringService:
        return gathering_service.GatheringService(
            mailbox,
            agent_cli.build_arm(config, arms.Arm.A, **limits),
            sink,
            max_steps=top.model_requests,
            time_limit_seconds=top.elapsed_seconds,
        )

    report: dict[str, Any] = {"model": config.llm_model, "ways": {}}
    problems: list[str] = []

    def note(way: str, row: dict[str, Any], problem: str | None) -> None:
        if problem is not None:
            problems.append(f"{way}, {row['case_id']}: {problem}")

    # 1. The four cases, each way.
    sound = service()
    rows = await evaluation.run_cases(sound, cases)
    report["ways"][COMMON] = _kept(rows)
    _told(COMMON, rows)
    for row in rows:
        note(COMMON, row, _sound_problem(row))
    for way, limits in STOPS.items():
        rows = await evaluation.run_cases(service(**limits), cases)
        report["ways"][way] = _kept(rows)
        _told(way, rows)
        if len(rows) != len(cases):
            problems.append(f"{way}: {len(rows)} rows for {len(cases)} cases")
        for row in rows:
            note(way, row, _stopped_problem(row))

    # 2. Stopped and normal runs in turn, in one set.
    report["in_turn"] = {}
    stopped_triggers = {by_id[one].trigger_id for one in FALLBACK_PASSES}
    in_turn = [by_id[one] for one in ("B1", "C2", "D1", "E2")]
    for way, limits in STOPS.items():
        title = f"in turn, {way} for {' and '.join(FALLBACK_PASSES)}"
        runner = _InTurn(service(**limits), sound, stopped_triggers)
        rows = await evaluation.run_cases(runner, in_turn)
        report["in_turn"][way] = _kept(rows)
        _told(title, rows)
        if [row["case_id"] for row in rows] != ["B1", "C2", "D1", "E2"]:
            problems.append(f"{title}: a row is missing or out of order")
        for row in rows:
            check = (
                _stopped_problem
                if row["case_id"] in FALLBACK_PASSES
                else _sound_problem
            )
            note(title, row, check(row))

    # 3. All development cases under each stop. No model call.
    report["all_cases"] = {}
    for way, limits in STOPS.items():
        title = f"all {len(every)} cases, {way}"
        rows = await evaluation.run_cases(service(**limits), every)
        passed = [row["case_id"] for row in rows if row["passed"]]
        by_brief = [
            row["case_id"] for row in rows if row.get("brief_checks_passed")
        ]
        report["all_cases"][way] = {
            "rows": len(rows),
            "crashed": sum(1 for row in rows if row["crashed"]),
            "stopped_by_budget": sum(
                1 for row in rows if row.get("stop_reason") == "budget"
            ),
            "writer_calls": sum(1 for row in rows if row.get("writer_called")),
            "passed": passed,
            # What the brief's own checks would have passed before.
            "brief_checks_alone_would_pass": by_brief,
        }
        print(
            f"{title}: {len(rows)} rows, {len(passed)} passed, the brief "
            f"checks alone would pass {len(by_brief)} "
            f"({', '.join(by_brief) or 'none'})"
        )
        if len(rows) != len(every):
            problems.append(f"{title}: {len(rows)} rows")
        for row in rows:
            note(title, row, _stopped_problem(row))

    report["problems"] = problems
    _OUT.write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    for problem in problems:
        print(f"PROBLEM  {problem}")
    print(f"{'OK' if not problems else 'FAIL'}  {_OUT.relative_to(_ROOT)}")
    return not problems


def main() -> None:
    """Runs the three parts and says whether a stopped run earned anything."""
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    try:
        passed = asyncio.run(_run())
    except connection.DatabaseUnavailableError as problem:
        sys.exit(f"NO DATABASE: {problem}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
