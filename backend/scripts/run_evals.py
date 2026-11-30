"""Runs every golden case through the agent and prints pass or fail.

    make evals
    cd backend && uv run python scripts/run_evals.py --case A1 --case D1

Each line of `evals/cases.jsonl` is one case: a trigger message, a goal,
and which earlier messages matter. The agent is built exactly as
`make agent` builds it, runs once per case, and its brief is checked by
code (`gathering/domain/grading.py`). No model judges anything.

Prints one line per case and a summary, and writes
`evals/results/<timestamp>.json`. A failing case is a result, not a crash:
the exit code is 0 unless a run could not be completed at all.
"""

import argparse
import asyncio
import datetime
import json
import os
import pathlib
import sys
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_CASES = _ROOT / "evals" / "cases.jsonl"
_RESULTS = _ROOT / "evals" / "results"

_FAKE_MODEL_WARNING = """
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
!!  LLM_MODEL is 'test'. This is the FAKE model: no network, canned text.   !!
!!  The results below say nothing about the agent. Set LLM_MODEL in .env.   !!
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
"""


def load_cases(path: pathlib.Path) -> list[grading.Case]:
    """Reads the golden set, one case per non-empty line."""
    lines = path.read_text("utf-8").splitlines()
    return [
        grading.Case.model_validate_json(line) for line in lines if line.strip()
    ]


async def _run_case(
    service: gathering_service.GatheringService, case: grading.Case
) -> dict[str, Any]:
    """Runs one case and returns its row of the results file."""
    row: dict[str, Any] = {
        "case_id": case.case_id,
        "behaviour": case.behaviour,
        "verified_by": case.verified_by,
    }
    try:
        result = await service.run(
            case.trigger_id, goal=case.goal, as_of=case.as_of
        )
    except Exception as error:  # noqa: BLE001  One bad run must not end the set.
        return row | {
            "passed": False,
            "crashed": True,
            "error": f"{type(error).__name__}: {error}",
            "checks": [],
        }
    trace = result.trace
    run = trace.run
    grade = grading.grade(case, trace)
    cited = sorted(
        {i for item in trace.brief.evidence for i in item.message_ids}
    )
    return row | {
        "passed": grade.passed,
        "crashed": False,
        "checks": [check.model_dump() for check in grade.checks],
        "model": run.model,
        "stop_reason": run.stop_reason.value,
        "model_calls": run.model_calls,
        "tool_calls": run.tool_calls,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "seconds": round(run.seconds, 2),
        "evidence_items": len(trace.brief.evidence),
        "cited_ids": cited,
        "gaps": len(trace.brief.gaps),
        "run_id": run.run_id,
        "trace_path": result.trace_path,
    }


def _line(row: dict[str, Any]) -> str:
    verdict = "PASS" if row["passed"] else "FAIL"
    head = f"{verdict}  {row['case_id']:<4}"
    if row["crashed"]:
        return f"{head}  the run crashed: {row['error']}"
    tokens = row["input_tokens"] + row["output_tokens"]
    line = (
        f"{head}  {row['model_calls']} model calls  "
        f"{row['tool_calls']} tool calls  {tokens:>6} tokens  "
        f"{row['seconds']:6.1f} s  {row['stop_reason']}"
    )
    failed = [check for check in row["checks"] if not check["passed"]]
    return "\n".join(
        [line, *(f"        {c['name']}: {c['detail']}" for c in failed)]
    )


async def _run_all(
    service: gathering_service.GatheringService, cases: list[grading.Case]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for case in cases:
        row = await _run_case(service, case)
        print(_line(row), flush=True)
        rows.append(row)
    return rows


def main() -> None:
    """Runs the golden set and writes the results file."""
    parser = argparse.ArgumentParser(
        prog="evals", description="Runs the golden set, pass or fail."
    )
    parser.add_argument(
        "--case",
        action="append",
        default=[],
        help="Run only this case_id. May be given more than once.",
    )
    arguments = parser.parse_args()

    # Pydantic AI prints a banner on the first run unless told not to.
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    config = settings.load()
    cases = load_cases(_CASES)
    if arguments.case:
        cases = [case for case in cases if case.case_id in arguments.case]
    if not cases:
        print("No cases to run.")
        sys.exit(2)

    fake = config.llm_model == "test"
    if fake:
        print(_FAKE_MODEL_WARNING)
    print(f"model   {config.llm_model}")
    print(
        f"limits  {config.agent_max_steps} steps, "
        f"{config.agent_time_limit_seconds:g} s per run"
    )
    print(f"cases   {len(cases)} from {_CASES.relative_to(_ROOT)}")
    print()

    started = datetime.datetime.now(datetime.UTC)
    service = agent_cli.build_service(config)
    rows = asyncio.run(_run_all(service, cases))

    passed = sum(1 for row in rows if row["passed"])
    crashed = sum(1 for row in rows if row["crashed"])
    unchecked = sum(1 for case in cases if case.verified_by == "model")
    _RESULTS.mkdir(parents=True, exist_ok=True)
    path = _RESULTS / f"{started:%Y%m%dT%H%M%SZ}.json"
    summary = {
        "started_at": started.isoformat(timespec="seconds"),
        "model": config.llm_model,
        "fake_model": fake,
        "max_steps": config.agent_max_steps,
        "time_limit_seconds": config.agent_time_limit_seconds,
        "cases": len(rows),
        "passed": passed,
        "failed": len(rows) - passed,
        "crashed": crashed,
        "cases_not_checked_by_a_person": unchecked,
        "seconds": round(sum(row.get("seconds", 0.0) for row in rows), 2),
        "results": rows,
    }
    path.write_text(json.dumps(summary, indent=2) + "\n", "utf-8")

    print()
    print(f"{passed} of {len(rows)} passed. Model: {config.llm_model}.")
    if unchecked:
        print(
            f"{unchecked} of {len(cases)} cases were written by a model and "
            "not yet checked by a person."
        )
    if fake:
        print(_FAKE_MODEL_WARNING)
    print(f"results {path.relative_to(_ROOT)}")
    sys.exit(1 if crashed else 0)


if __name__ == "__main__":
    main()
