"""Runs an arm as it is and weakened, and says whether the scores fell.

    make evals-can-fail                       arm A, search switched off
    make evals-can-fail CONTROL=bare_writer   the writer's instructions gone
    make evals-can-fail SET=all               all 17 development cases

An eval that gives a broken agent the score of the working one measures
nothing. This runs the same cases twice with the real model, on the same
mail and under the same limits: once as the arm is, once with one part
weakened on purpose (`infrastructure/search_controls.py`). Nothing is
read from a saved run.

Which numbers must fall depends on what was broken:

- a weakened search: less of the needed evidence reaches the writer,
- a bare writer: the same evidence reaches it, and the briefs get worse
  (sources, what the brief uses, cases passed).

Exit code 0 when they fell, 1 when the weakened run scored as well, 2
when the runs could not be made.
"""

import argparse
import asyncio
import os
import sys
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import evaluation
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import aspects
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.infrastructure import search_controls
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.runtime import settings

AS_IT_IS = "as it is"


def _run(
    config: settings.Settings,
    cases: list[grading.Case],
    arm: str,
    snapshot: str,
    control: search_controls.Control | None,
) -> list[dict[str, Any]]:
    service = agent_cli.build_service(
        config, arm=arm, snapshot=snapshot, control=control
    )
    name = AS_IT_IS if control is None else control.value
    reads_memory = arms.reads_memory(arms.Arm(arm))

    def tell(row: dict[str, Any]) -> None:
        verdict = "PASS" if row["passed"] else "FAIL"
        print(f"  {name:<12} {row['case_id']:<4} {verdict}", flush=True)

    return asyncio.run(
        evaluation.run_cases(
            service,
            cases,
            tell=tell,
            stored=agent_cli.stored_mail(config) if reads_memory else None,
            on_aspects=True,
        )
    )


def score(rows: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """The scorecard of one run: per line, how many of how many."""
    tally = aspects.tally(evaluation.aspect_reports(rows))
    grades, needs = tally["aspects"], tally["needs"]
    card = {
        "needed evidence shown to the writer": (
            needs["reached_the_writer"],
            needs["needs"],
        ),
        "needed evidence used by the brief": (needs["used"], needs["needs"]),
    }
    for aspect in aspects.Aspect:
        card[aspect.value] = (
            grades[f"{aspect.value}_passed"],
            grades[f"{aspect.value}_graded"],
        )
    card["cases passed"] = (sum(1 for row in rows if row["passed"]), len(rows))
    return card


def fell(
    control: search_controls.Control,
    real: dict[str, tuple[int, int]],
    weak: dict[str, tuple[int, int]],
) -> tuple[bool, str]:
    """Whether the weakened run scored lower where it has to, and why."""
    if control.weakens_search:
        line = "needed evidence shown to the writer"
        lower = weak[line][0] < real[line][0]
        return (
            lower,
            f"{line}: {real[line][0]} as it is, {weak[line][0]} weakened",
        )
    lines = ("sources", "needed evidence used by the brief", "cases passed")
    before = sum(real[line][0] for line in lines)
    after = sum(weak[line][0] for line in lines)
    return (
        after < before,
        f"{', '.join(lines)} together: {before} as it is, {after} weakened",
    )


def main() -> None:
    """Runs both and prints the two scorecards side by side."""
    parser = argparse.ArgumentParser(prog="evals_can_fail", description=__doc__)
    parser.add_argument("--arm", default="A", choices=agent_cli.ARMS)
    parser.add_argument("--snapshot", default="dev-500-v7")
    parser.add_argument(
        "--set",
        dest="case_set",
        default=agent_cli.GOLDEN,
        # Development cases only. The held-out set is run once, by the
        # eval runner.
        choices=agent_cli.CASE_SETS,
    )
    parser.add_argument(
        "--control",
        default=search_controls.Control.NO_SEARCH.value,
        choices=[control.value for control in search_controls.Control],
    )
    arguments = parser.parse_args()
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    config = settings.load()
    if config.llm_model == "test":
        print("LLM_MODEL is the fake model, so there is no agent to weaken.")
        print("Set LLM_MODEL in .env (see .env.example), then run again.")
        sys.exit(2)
    control = search_controls.Control(arguments.control)
    cases = agent_cli.load_cases(config, arguments.case_set)
    print(
        f"arm {arguments.arm}, {len(cases)} cases ({arguments.case_set}), "
        f"model {config.llm_model}, mail of snapshot {arguments.snapshot}"
    )
    print(f"weakened on purpose: {control.value}")
    try:
        real_rows = _run(config, cases, arguments.arm, arguments.snapshot, None)
        weak_rows = _run(
            config, cases, arguments.arm, arguments.snapshot, control
        )
    except connection.DatabaseUnavailableError as problem:
        print(f"NO DATABASE: {problem}")
        print("Start it with `make db`, then run `make ingest` once.")
        sys.exit(2)
    except agent_cli.SnapshotError as problem:
        print(f"NO SNAPSHOT: {problem}")
        sys.exit(2)
    real, weak = score(real_rows), score(weak_rows)

    print()
    print(f"{'':<38} {AS_IT_IS:>10}  {control.value:>12}")
    for line, (got, of) in real.items():
        weak_got, weak_of = weak[line]
        print(
            f"{line:<38} {f'{got} of {of}':>10}  "
            f"{f'{weak_got} of {weak_of}':>12}"
        )
    lower, why = fell(control, real, weak)
    print()
    print(f"{'LOWER' if lower else 'NOT LOWER'}  {why}")
    if not lower:
        print("The weakened arm scored as well: the eval did not notice.")
    sys.exit(0 if lower else 1)


if __name__ == "__main__":
    main()
