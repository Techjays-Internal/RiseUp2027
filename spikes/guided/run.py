"""Runs a case file through the guided loop and grades it. A spike.

    cd backend
    uv run python ../spikes/guided/run.py --runs 2
    uv run python ../spikes/guided/run.py --case A1
    uv run python ../spikes/guided/run.py --cases ../evals/search_hard.jsonl
    uv run python ../spikes/guided/run.py --agent baseline --runs 2
    uv run --with numpy python ../spikes/guided/run.py --first-look search

Each case runs through the same service and the same checks as
`make evals` (`gathering/domain/grading.py`), so a pass here means what a
pass means there. `--agent baseline` and `--agent utility` run the app's
two agents through this runner, for a case file `make evals` cannot read.

`--first-look` joins the two spikes: the utility search of
`spikes/retrieval/utility_search.py` (level 1, arithmetic only) ranks the
whole mailbox from the trigger. `opening` lists its five best results in
the guided loop's first message. `search` adds them, three at a time, to
the results of the model's own searches. It needs numpy.

For the guided loop it also prints what the model did with the numbers.
Results go to `runs/retrieval_lab/guided/`, not to `evals/results/`.
"""

import argparse
import asyncio
import datetime
import json
import os
import pathlib
import sys
from typing import Any

import agent as guided

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import agents
from utility_driven_rag_agent.gathering.infrastructure import case_files
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import trace_files
from utility_driven_rag_agent.gathering.infrastructure import utility_adapters
from utility_driven_rag_agent.runtime import settings

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "runs" / "retrieval_lab" / "guided"
GOLDEN = ROOT / "evals" / "cases.jsonl"
LOOKUPS = ("search_mail", "get_thread")


async def build_first_look() -> guided.FirstLook:
    """The utility search, level 1, as the guided loop's first look."""
    sys.path.insert(0, str(ROOT / "spikes" / "retrieval"))
    import bench as benches  # noqa: PLC0415
    import mine_cases  # noqa: PLC0415
    import utility_search  # noqa: PLC0415

    bench = benches.Bench()
    store = await utility_search.build_store(bench)
    numbers = utility_search.Numbers()

    async def first_look(
        request: gathering_service.RunRequest,
    ) -> list[tuple[str, float]]:
        if request.trigger_message is None:
            return []
        case = mine_cases._case(request.trigger_message)  # noqa: SLF001
        return await utility_search.worth_reading(store, numbers, bench, case)

    return first_look


def build_service(
    config: settings.Settings,
    agent: str,
    first_look: guided.FirstLook | None = None,
    first_look_in: str = guided.OPENING,
) -> gathering_service.GatheringService:
    """Builds the gathering use case around one of the three agents."""
    mailbox = jsonl_mailbox.JsonlMailbox(ROOT / config.mailbox_path)
    if agent == guided.AGENT_NAME:
        read_model, write_model, name = utility_adapters.build_models(
            config.llm_model, config.ollama_base_url
        )
        gather_model, _, _ = agents.build_models(
            config.llm_model, config.ollama_base_url
        )
        built: gathering_service.GatheringAgent = guided.GuidedGatherer(
            mailbox,
            read_model=read_model,
            gather_model=gather_model,
            write_model=write_model,
            model_name=name,
            owner=config.mailbox_owner,
            context_tokens=config.llm_context_tokens,
            first_look=first_look,
            first_look_in=first_look_in,
        )
    else:
        built = agent_cli.build_agent(config, mailbox, agent)
    return gathering_service.GatheringService(
        mailbox,
        built,
        trace_files.FileTraceSink(OUT / "traces"),
        max_steps=config.agent_max_steps,
        time_limit_seconds=config.agent_time_limit_seconds,
    )


def numbers_used(trace: traces.Trace) -> dict[str, Any]:
    """What the model did with the numbers, read from a guided trace."""
    offers: list[dict[str, Any]] = []
    advice_at_stop: dict[str, Any] = {}
    advised_stop = False
    lookups_against_advice = 0
    for event in trace.events:
        if event.kind is traces.EventKind.READING_FINISHED:
            advised_stop = all(s.likelihood <= 0 for s in event.states)
        elif event.kind is traces.EventKind.ITEM_TAKEN:
            advised_stop = event.detail.endswith("Advice: stop.")
        elif event.kind is traces.EventKind.GATHERING_STOPPED:
            found = json.loads(event.detail)
            offers = found["offers"]
            advice_at_stop = found["advice_at_stop"]
        elif (
            event.kind is traces.EventKind.STEP
            and event.name in LOOKUPS
            and advised_stop
        ):
            lookups_against_advice += 1
    added = [o for o in offers if o["via"] == "estimate"]
    first = [o for o in offers if o["via"] == "trigger"]
    kept = [o for o in offers if o["kept_need"]]
    opened = [o for o in offers if o["opened"]]
    return {
        "offered": len(offers),
        "opened": len(opened),
        "kept": [
            {
                "id": o["id"],
                "via": o["via"],
                "estimate": round(o["estimate"], 2),
                "estimate_need": o["estimate_need"],
                "need": o["kept_need"],
                "strength": o["kept_strength"],
            }
            for o in kept
        ],
        # Opened and not kept: the model read it and judged it not needed.
        "opened_not_kept": [
            {"id": o["id"], "estimate": round(o["estimate"], 2)}
            for o in opened
            if not o["kept_need"]
        ],
        "added_by_estimate": len(added),
        "added_then_opened": sum(1 for o in added if o["opened"]),
        "added_then_kept": sum(1 for o in added if o["kept_need"]),
        "first_look": [o["id"] for o in first],
        "first_look_opened": sum(1 for o in first if o["opened"]),
        "first_look_kept": sum(1 for o in first if o["kept_need"]),
        "advised_to_stop_at_end": advice_at_stop.get("stop"),
        "lookups_against_stop_advice": lookups_against_advice,
    }


async def run_case(
    service: gathering_service.GatheringService, case: grading.Case
) -> dict[str, Any]:
    """Runs one case and returns its row of the results file."""
    row: dict[str, Any] = {"case_id": case.case_id}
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
    calls: dict[str, int] = {}
    for step in trace.steps:
        if step.kind is traces.StepKind.TOOL:
            calls[step.name] = calls.get(step.name, 0) + 1
    largest = max(
        (
            step.input_tokens
            for step in trace.steps
            if step.kind is traces.StepKind.MODEL
        ),
        default=0,
    )
    row |= {
        "passed": grade.passed,
        "crashed": False,
        "checks": [check.model_dump() for check in grade.checks],
        "stop_reason": run.stop_reason.value,
        "stop_detail": run.stop_detail,
        "model_calls": run.model_calls,
        "tool_calls": calls,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "largest_prompt": largest,
        "seconds": round(run.seconds, 2),
        "cited_ids": sorted(
            {i for item in trace.brief.evidence for i in item.message_ids}
        ),
        "run_id": run.run_id,
        "scoring": run.scoring,
        "trace_path": result.trace_path,
    }
    if run.agent == guided.AGENT_NAME:
        row["numbers"] = numbers_used(trace)
    return row


def line(row: dict[str, Any]) -> str:
    """One case as one printed line, with its failed checks under it."""
    verdict = "PASS" if row["passed"] else "FAIL"
    head = f"{verdict}  {row['case_id']:<4}"
    if row["crashed"]:
        return f"{head}  the run crashed: {row['error']}"
    tokens = row["input_tokens"] + row["output_tokens"]
    calls = row["tool_calls"]
    tools = " ".join(f"{name}={count}" for name, count in calls.items())
    text = (
        f"{head}  {row['model_calls']} model calls  {tokens:>6} tokens  "
        f"{row['seconds']:6.1f} s  {row['stop_reason']:<10} {tools}"
    )
    lines = [text]
    lines += [
        f"        {check['name']}: {check['detail']}"
        for check in row["checks"]
        if not check["passed"]
    ]
    used = row.get("numbers")
    if used:
        kept = ", ".join(
            f"{k['id']} ({k['need']}, {k['strength']}, est {k['estimate']:+.1f})"
            for k in used["kept"]
        )
        lines.append(
            f"        kept: {kept or 'nothing'}. Added by estimate: "
            f"{used['added_by_estimate']}, opened {used['added_then_opened']}, "
            f"kept {used['added_then_kept']}."
        )
        if used["first_look"]:
            cited = set(row["cited_ids"]) & set(used["first_look"])
            lines.append(
                f"        first look: {len(used['first_look'])} listed, "
                f"opened {used['first_look_opened']}, "
                f"kept {used['first_look_kept']}, cited {len(cited)}."
            )
    return "\n".join(lines)


async def run_set(
    service: gathering_service.GatheringService, cases: list[grading.Case]
) -> list[dict[str, Any]]:
    """Runs every case once, printing each as it finishes."""
    rows: list[dict[str, Any]] = []
    for case in cases:
        row = await run_case(service, case)
        print(line(row), flush=True)
        rows.append(row)
    return rows


def main() -> None:
    """Runs the case file the asked number of times and writes the results."""
    parser = argparse.ArgumentParser(
        description="Runs a case file through the guided loop."
    )
    parser.add_argument("--cases", type=pathlib.Path, default=GOLDEN)
    parser.add_argument("--case", action="append", default=[])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument(
        "--agent",
        choices=(guided.AGENT_NAME, *agent_cli.AGENT_KINDS),
        default=guided.AGENT_NAME,
    )
    parser.add_argument(
        "--first-look",
        choices=(guided.OPENING, guided.SEARCH),
        help=(
            "Join the utility search of spikes/retrieval. opening: its "
            "best five are listed in the model's first message. search: "
            "they are added to the results of the model's own searches."
        ),
    )
    arguments = parser.parse_args()
    if arguments.first_look and arguments.agent != guided.AGENT_NAME:
        parser.error("--first-look is for the guided agent only.")

    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    config = settings.load()
    path = arguments.cases.resolve()
    cases = case_files.load_cases(path)
    if arguments.case:
        cases = [case for case in cases if case.case_id in arguments.case]
    if not cases:
        print("No cases to run.")
        sys.exit(2)
    if config.llm_model == "test":
        print("LLM_MODEL is 'test': the FAKE model. Results mean nothing.\n")
    label = arguments.agent + (
        f"-firstlook-{arguments.first_look}" if arguments.first_look else ""
    )
    print(f"agent   {label}")
    print(f"model   {config.llm_model}")
    print(
        f"limits  {config.agent_max_steps} steps, "
        f"{config.agent_time_limit_seconds:g} s per run"
    )
    print(f"cases   {len(cases)} from {path}")

    started = datetime.datetime.now(datetime.UTC)
    first_look = (
        asyncio.run(build_first_look()) if arguments.first_look else None
    )
    service = build_service(
        config,
        arguments.agent,
        first_look,
        arguments.first_look or guided.OPENING,
    )
    runs: list[list[dict[str, Any]]] = []
    for number in range(1, arguments.runs + 1):
        print(f"\nrun {number} of {arguments.runs}")
        rows = asyncio.run(run_set(service, cases))
        passed = sum(1 for row in rows if row["passed"])
        print(f"{passed} of {len(rows)} passed.")
        runs.append(rows)

    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{started:%Y%m%dT%H%M%SZ}-{label}.json"
    out.write_text(
        json.dumps(
            {
                "started_at": started.isoformat(timespec="seconds"),
                "agent": label,
                "model": config.llm_model,
                "cases_file": str(path),
                "max_steps": config.agent_max_steps,
                "time_limit_seconds": config.agent_time_limit_seconds,
                "passed_per_run": [
                    sum(1 for row in rows if row["passed"]) for rows in runs
                ],
                "runs": runs,
            },
            indent=2,
        )
        + "\n",
        "utf-8",
    )
    print(f"\nresults {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
