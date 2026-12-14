"""Runs a set of cases through one agent or arm and prints pass or fail.

    make evals
    make evals ARM=A SET=all
    make evals ARM=B SET=all SNAPSHOT=dev-500-v7
    cd backend && uv run python scripts/run_evals.py --case A1 --case D1

Each line of a case file is one case: a trigger message, a goal, and
which earlier messages matter. The sets are `golden`
(`evals/cases.jsonl`, 12 cases), `search_hard`
(`evals/search_hard.jsonl`, 5 cases) and `all` (both, 17 cases). The
agent is built exactly as `make agent` builds it, runs once per case,
and its brief is checked by code (`gathering/domain/grading.py`). No
model judges anything. The rows are built in
`gathering/application/evaluation.py`.

`--arm A` runs arm A of the shared pipeline in place of an older agent.
It needs the database: `make db`, then `make ingest` once.

`--snapshot <label>` names a frozen memory snapshot. The arm's search is
then held to that snapshot's mail, and an arm that reads memory (B) reads
its claims. Two arms run on one label see the same mail, so they can be
compared. `--memory-tokens` sets memory's share of the evidence tokens.

Prints one line per case and a summary, and writes
`evals/results/<timestamp>.json`. A failing case is a result, not a crash:
the exit code is 0 unless a run could not be completed at all. A run
whose search failed or was refused, or whose writer was never called, is
a result too: it gets its row, with nothing counted as shown, and the
next case runs.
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
from utility_driven_rag_agent.gathering.application import controller
from utility_driven_rag_agent.gathering.application import evaluation
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import aspects
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.infrastructure import (
    controller_adapters,
)
from utility_driven_rag_agent.gathering.infrastructure import estimator_adapters
from utility_driven_rag_agent.gathering.infrastructure import search_controls
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_RESULTS = _ROOT / "evals" / "results"
# The decision model's answers of arm F, one file per batch.
_DECISIONS = _ROOT / "evals" / "decision"

# Changes under test. Off for the arms as they are compared.
# See `controller.ControllerAgent`.
CHANGE_QUIET_PLAN = "no_memory_when_nothing_planned"
# See `pipeline_adapters.NOTHING_SHOWN_NOTE`.
CHANGE_NOTE = "no_citation_when_nothing_shown"
CHANGES = (CHANGE_QUIET_PLAN, CHANGE_NOTE)

# The record of the one held-out run: its id, and every step of it.
HELD_OUT_RUN = _ROOT / "evals" / "held_out_run.json"


class HeldOutRefusedError(Exception):
    """The held-out cases may not be run this way, or not again."""


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def open_held_out_step(
    run_id: str, step: dict[str, Any], record: pathlib.Path = HELD_OUT_RUN
) -> None:
    """Marks one step of the held-out run as started, before it starts.

    The held-out cases are run once: one run id, and each step of it (an
    arm, its changes, a repetition) once. The step is written down
    before a case is read, so a run that dies is on record too and is
    not quietly made again.

    Args:
        run_id: The id of the one held-out run.
        step: What this invocation runs: arm, change, repetition.
        record: The record file.

    Raises:
        HeldOutRefusedError: Another run id is on record, the run is closed,
            or this step was started before.
    """
    saved: dict[str, Any] = (
        json.loads(record.read_text("utf-8"))
        if record.is_file()
        else {"run_id": run_id, "opened_at": _now(), "steps": []}
    )
    if saved["run_id"] != run_id:
        raise HeldOutRefusedError(
            f"the held-out cases were already run as {saved['run_id']!r}. "
            "They are run once."
        )
    if saved.get("closed_at"):
        raise HeldOutRefusedError(
            f"held-out run {run_id!r} was closed at {saved['closed_at']}."
        )
    if any(
        all(done.get(key) == value for key, value in step.items())
        for done in saved["steps"]
    ):
        raise HeldOutRefusedError(
            f"this step of held-out run {run_id!r} was started before: "
            f"{step}. It is not run again."
        )
    saved["steps"].append({**step, "started_at": _now()})
    record.write_text(json.dumps(saved, indent=2) + "\n", "utf-8")


def end_held_out_step(
    results: str, crashed: int, record: pathlib.Path = HELD_OUT_RUN
) -> None:
    """Writes down that the step last started has ended, and its file."""
    saved = json.loads(record.read_text("utf-8"))
    saved["steps"][-1].update(
        {"finished_at": _now(), "results": results, "crashed_runs": crashed}
    )
    record.write_text(json.dumps(saved, indent=2) + "\n", "utf-8")


def close_held_out(run_id: str, record: pathlib.Path = HELD_OUT_RUN) -> None:
    """Closes the held-out run: no step can be started after this.

    Raises:
        HeldOutRefusedError: No such run is on record.
    """
    if not record.is_file():
        raise HeldOutRefusedError("no held-out run is on record.")
    saved = json.loads(record.read_text("utf-8"))
    if saved["run_id"] != run_id:
        raise HeldOutRefusedError(f"the run on record is {saved['run_id']!r}.")
    saved.setdefault("closed_at", _now())
    record.write_text(json.dumps(saved, indent=2) + "\n", "utf-8")


_FAKE_MODEL_WARNING = """
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
!!  LLM_MODEL is 'test'. This is the FAKE model: no network, canned text.   !!
!!  The results below say nothing about the agent. Set LLM_MODEL in .env.   !!
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
"""


def _versions(config: settings.Settings) -> dict[str, str]:
    """The digests of the local models of a run, and Ollama's version.

    Empty for a model that is not served by Ollama, and where the
    server does not say.
    """
    found: dict[str, str] = {}
    for role, name in (
        ("writer", config.llm_model),
        ("embedding", config.embed_model),
    ):
        if not name.startswith("ollama:"):
            continue
        digest, version = estimator_adapters.model_facts(
            config.ollama_base_url, name.removeprefix("ollama:")
        )
        found[role] = digest
        found["ollama"] = version
    return found


def _cost_line(rows: list[dict[str, Any]]) -> str:
    """What a run cost and how long it took, per case."""
    ran = [row for row in rows if not row.get("crashed")]
    if not ran:
        return "Cost and time per case: no run finished."

    def mean(key: str) -> float:
        return sum(row.get(key) or 0 for row in ran) / len(ran)

    slowest = max(row.get("seconds") or 0.0 for row in ran)
    return (
        f"Cost per case (mean of {len(ran)}): "
        f"{mean('model_calls'):.2f} model calls, "
        f"{mean('tool_calls'):.2f} tool calls, "
        f"{mean('input_tokens'):,.0f} tokens in, "
        f"{mean('output_tokens'):,.0f} out. "
        f"Time: mean {mean('seconds'):.1f} s, slowest {slowest:.1f} s."
    )


def main() -> None:
    """Runs the golden set and writes the results file."""
    parser = argparse.ArgumentParser(
        prog="evals", description="Runs a case set, pass or fail."
    )
    parser.add_argument(
        "--set",
        dest="case_set",
        choices=(*agent_cli.CASE_SETS, agent_cli.HELD_OUT),
        default=agent_cli.GOLDEN,
        help=(
            "Which cases. Default: golden. held_out is run once and "
            "needs --held-out-run."
        ),
    )
    parser.add_argument(
        "--held-out-run",
        help=(
            "With --set held_out: the id of the one held-out run. Each "
            "step of it (arm, changes, repetition) runs once."
        ),
    )
    parser.add_argument(
        "--held-out-close",
        action="store_true",
        help="With --held-out-run: close that run and run nothing.",
    )
    parser.add_argument(
        "--arm",
        choices=agent_cli.ARMS,
        help="Run this arm of the shared pipeline (needs make db).",
    )
    parser.add_argument(
        "--case",
        action="append",
        default=[],
        help="Run only this case_id. May be given more than once.",
    )
    parser.add_argument(
        "--agent",
        choices=agent_cli.AGENT_KINDS,
        help="Which agent to run. Default: AGENT_KIND, else baseline.",
    )
    parser.add_argument(
        "--snapshot",
        help="With --arm: the label of a frozen memory snapshot.",
    )
    parser.add_argument(
        "--memory-tokens",
        type=int,
        help="With an arm that reads memory: its share of the evidence.",
    )
    parser.add_argument(
        "--repetition",
        type=int,
        default=1,
        help="Which repetition of the experiment this run is. Default: 1.",
    )
    parser.add_argument(
        "--decision-batch",
        type=pathlib.Path,
        help=(
            "With --arm F: the saved answers of the decision model to "
            "use. Default: ask it now about every case, before the runs."
        ),
    )
    parser.add_argument(
        "--control",
        choices=[control.value for control in search_controls.Control],
        help=(
            "With --arm: weaken the search on purpose, to check that "
            "the graders notice. The file says so and is no arm result."
        ),
    )
    parser.add_argument(
        "--change",
        help=(
            "With --arm: changes under test, off for the arms as they "
            "are compared. One name or several with commas. "
            "no_memory_when_nothing_planned (arms C to G): a plan of no "
            "lookup also keeps the memory read from the writer. "
            "no_citation_when_nothing_shown: a writer shown nothing is "
            "told that the trigger is not evidence."
        ),
    )
    arguments = parser.parse_args()
    if arguments.arm and arguments.agent:
        parser.error("give --arm or --agent, not both")
    if arguments.snapshot and not arguments.arm:
        parser.error("--snapshot goes with --arm")
    if arguments.control and not arguments.arm:
        parser.error("--control goes with --arm")
    changes = sorted(set(filter(None, (arguments.change or "").split(","))))
    for one in changes:
        if one not in CHANGES:
            parser.error(f"--change: {one} is not one of {', '.join(CHANGES)}")
    if changes and not arguments.arm:
        parser.error("--change goes with --arm")
    if CHANGE_QUIET_PLAN in changes and arguments.arm not in "CDEFG":
        parser.error(f"--change {CHANGE_QUIET_PLAN} goes with --arm C to G")
    arguments.change = ",".join(changes) or None
    held_out = arguments.case_set == agent_cli.HELD_OUT
    if arguments.held_out_close:
        try:
            close_held_out(arguments.held_out_run or "")
        except HeldOutRefusedError as problem:
            print(f"REFUSED: {problem}")
            sys.exit(2)
        print(f"held-out run {arguments.held_out_run} is closed")
        sys.exit(0)
    if held_out != bool(arguments.held_out_run):
        parser.error("--set held_out and --held-out-run go together")
    if held_out and (arguments.case or arguments.control or not arguments.arm):
        parser.error("the held-out set is run whole, on an arm, uncontrolled")
    if held_out:
        try:
            open_held_out_step(
                arguments.held_out_run,
                {
                    "arm": arguments.arm,
                    "change": arguments.change,
                    "repetition": arguments.repetition,
                },
            )
        except HeldOutRefusedError as problem:
            print(f"REFUSED: {problem}")
            sys.exit(2)

    # Pydantic AI prints a banner on the first run unless told not to.
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    config = settings.load()
    files = agent_cli.case_files_of(config, arguments.case_set)
    cases = agent_cli.load_cases(config, arguments.case_set)
    if arguments.case:
        cases = [case for case in cases if case.case_id in arguments.case]
    if not cases:
        print("No cases to run.")
        sys.exit(2)

    fake = config.llm_model == "test"
    if fake:
        print(_FAKE_MODEL_WARNING)
    arm: str | None = arguments.arm
    agent = (
        f"arm-{arm.lower()}" if arm else arguments.agent or config.agent_kind
    )
    print(f"agent   {agent}")
    print(f"model   {config.llm_model}")
    if arm:
        print(f"search  {config.embed_model} vectors and full text, Postgres")
        if arguments.control:
            print(f"CONTROL weakened on purpose: {arguments.control}")
        if arguments.change:
            print(f"CHANGE  under test: {arguments.change}")
        print("limits  the pipeline's ceilings (ADR-1217-2008)")
        if arguments.snapshot:
            print(f"mail    only the mail of snapshot {arguments.snapshot}")
    else:
        print(
            f"limits  {config.agent_max_steps} steps, "
            f"{config.agent_time_limit_seconds:g} s per run"
        )
    told = ", ".join(str(path.relative_to(_ROOT)) for path in files)
    print(f"cases   {len(cases)} from {told}")
    print()

    started = datetime.datetime.now(datetime.UTC)
    batch: estimator_adapters.Batch | None = None
    batch_path: pathlib.Path | None = arguments.decision_batch
    saved_answers: estimator_adapters.BatchedEstimator | None = None
    try:
        if arm == arms.Arm.F.value:
            # The decision model answers for every case first, one
            # request each. The runs then read those answers, so the
            # two models are never switched between cases
            # (ADR-1217-2007).
            if batch_path is not None:
                batch = estimator_adapters.Batch.model_validate_json(
                    batch_path.read_text("utf-8")
                )
                print(f"decision model answers from {batch_path}")
            else:
                batch = asyncio.run(
                    agent_cli.decision_batch(
                        config,
                        cases,
                        snapshot=arguments.snapshot,
                        memory_tokens=arguments.memory_tokens,
                        repetition=arguments.repetition,
                        tell=lambda text: print(text, flush=True),
                    )
                )
                _DECISIONS.mkdir(parents=True, exist_ok=True)
                batch_path = _DECISIONS / (
                    f"{started:%Y%m%dT%H%M%SZ}-r{arguments.repetition}.json"
                )
                batch_path.write_text(
                    batch.model_dump_json(indent=2) + "\n", "utf-8"
                )
                print(f"decision model answers saved to {batch_path}")
            # The runs say what they are: the model set for this run,
            # the version of it served now, and the repetition asked
            # for. Answers made for another of the three are not read.
            digest, _ = estimator_adapters.model_facts(
                config.ollama_base_url, config.decision_model
            )
            saved_answers = estimator_adapters.BatchedEstimator(
                batch,
                owner=config.mailbox_owner,
                model=config.decision_model,
                model_digest=digest,
                repetition=arguments.repetition,
            )
            if saved_answers.made_for_something_else:
                print(
                    "!! THE SAVED ANSWERS ARE NOT USED: "
                    f"{saved_answers.made_for_something_else}."
                )
                print(
                    "!! Every run goes on without numerical advice and "
                    "is flagged."
                )
            print()
        service = agent_cli.build_service(
            config,
            agent=None if arm else agent,
            arm=arm,
            snapshot=arguments.snapshot,
            memory_tokens=arguments.memory_tokens,
            estimator=saved_answers,
            control=(
                search_controls.Control(arguments.control)
                if arguments.control
                else None
            ),
            quiet_when_nothing_planned=CHANGE_QUIET_PLAN in changes,
            note_when_nothing_shown=CHANGE_NOTE in changes,
        )
    except connection.DatabaseUnavailableError as problem:
        print(f"NO DATABASE: {problem}")
        print("Start it with `make db`, then run `make ingest` once.")
        sys.exit(2)
    except agent_cli.SnapshotError as problem:
        print(f"NO SNAPSHOT: {problem}")
        sys.exit(2)
    reads_memory = bool(arm) and arms.reads_memory(arms.Arm(arm))
    rows = asyncio.run(
        evaluation.run_cases(
            service,
            cases,
            tell=lambda row: print(evaluation.line(row), flush=True),
            # Where a needed sentence stands is read from the stored mail.
            stored=agent_cli.stored_mail(config) if reads_memory else None,
            # A failed run of an arm keeps what its case needs.
            on_aspects=bool(arm),
        )
    )

    passed = sum(1 for row in rows if row["passed"])
    crashed = sum(1 for row in rows if row["crashed"])
    unreadable = sum(
        1 for row in rows if row.get("failure") == evaluation.RECORD_UNREADABLE
    )
    unchecked = sum(1 for case in cases if case.verified_by == "model")
    _RESULTS.mkdir(parents=True, exist_ok=True)
    path = _RESULTS / f"{started:%Y%m%dT%H%M%SZ}.json"
    summary = {
        "started_at": started.isoformat(timespec="seconds"),
        "agent": agent,
        "arm": arm,
        "case_set": arguments.case_set,
        # The id of the one held-out run this file is a step of, or None.
        "held_out_run": arguments.held_out_run,
        "embed_model": config.embed_model if arm else None,
        "scoring": next(
            (row["scoring"] for row in rows if row.get("scoring")), None
        ),
        "model": config.llm_model,
        "fake_model": fake,
        # The versions of the local models, as Ollama lists them.
        "model_versions": _versions(config) if arm and not fake else None,
        # An arm runs inside the pipeline's ceilings, not these settings.
        "max_steps": None if arm else config.agent_max_steps,
        "time_limit_seconds": (
            None if arm else config.agent_time_limit_seconds
        ),
        "ceilings": budgets.Ceilings().model_dump() if arm else None,
        # The frozen snapshot the search was held to, and the memory read.
        "snapshot": arguments.snapshot,
        "memory_snapshot": next(
            (
                row["memory_snapshot"]
                for row in rows
                if row.get("memory_snapshot")
            ),
            None,
        ),
        "memory_tokens": (
            (
                pipeline.MEMORY_TOKENS
                if arguments.memory_tokens is None
                else arguments.memory_tokens
            )
            if reads_memory
            else None
        ),
        # Arms C to G: what pins the controller's calls. Its model and
        # settings are the writer's (temperature 0, seed 0).
        "controller": (
            {
                "plan_system_sha256": controller.fingerprint(
                    controller_adapters.PLAN_SYSTEM
                ),
                "decide_system_sha256": controller.fingerprint(
                    controller_adapters.DECIDE_SYSTEM
                ),
                "plan_output_tokens": controller.PLAN_OUTPUT_TOKENS,
                "decision_output_tokens": controller.DECISION_OUTPUT_TOKENS,
                "advice_seed": (
                    config.advice_seed if arm == arms.Arm.G.value else None
                ),
            }
            if arm and arms.has_controller(arms.Arm(arm))
            else None
        ),
        "repetition": arguments.repetition,
        # A search weakened on purpose. None for every arm result.
        "control": arguments.control,
        # A change under test. None for the arms as they are compared.
        "change": arguments.change,
        # Arm F: the decision model's answers the runs read, made in
        # one batch before them. Its times are the batch's, not a
        # user's waiting time.
        "decision_model": (
            {
                "batch": str(batch_path.resolve().relative_to(_ROOT))
                if batch_path is not None
                else None,
                "model": batch.model,
                "model_digest": batch.model_digest,
                "ollama_version": batch.ollama_version,
                "context_tokens": batch.context_tokens,
                "repetition": batch.repetition,
                # Why no answer of the batch was read, or "".
                "not_used": (
                    saved_answers.made_for_something_else
                    if saved_answers is not None
                    else ""
                ),
                "startup_seconds": batch.startup_seconds,
                "wall_seconds": batch.wall_seconds,
                "requests": sum(one.requests for one in batch.entries),
                "answers": sum(
                    1 for one in batch.entries if one.likelihood is not None
                ),
                "no_answer": sum(
                    1 for one in batch.entries if one.likelihood is None
                ),
            }
            if batch is not None
            else None
        ),
        # Runs where a call of the controller or of the estimator
        # failed and the run went on without it.
        "degraded_runs": sum(1 for row in rows if row.get("degraded")),
        "cases": len(rows),
        "passed": passed,
        "failed": len(rows) - passed,
        "crashed": crashed,
        # Of the crashed: runs that ended, with a record nobody could read.
        "records_unreadable": unreadable,
        "cases_not_checked_by_a_person": unchecked,
        "separate_grades": (
            aspects.tally(evaluation.aspect_reports(rows)) if arm else None
        ),
        "seconds": round(sum(row.get("seconds", 0.0) for row in rows), 2),
        "results": rows,
    }
    path.write_text(json.dumps(summary, indent=2) + "\n", "utf-8")

    print()
    print(
        f"{passed} of {len(rows)} passed. Agent: {agent}. "
        f"Model: {config.llm_model}."
    )
    if arm:
        for text in evaluation.aspect_lines(rows):
            print(text)
    print(_cost_line(rows))
    if unchecked:
        print(
            f"{unchecked} of {len(cases)} cases were written by a model and "
            "not yet checked by a person."
        )
    if fake:
        print(_FAKE_MODEL_WARNING)
    print(f"results {path.relative_to(_ROOT)}")
    if held_out:
        end_held_out_step(str(path.relative_to(_ROOT)), crashed)
    sys.exit(1 if crashed else 0)


if __name__ == "__main__":
    main()
