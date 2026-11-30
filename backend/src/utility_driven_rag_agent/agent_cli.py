"""Composition root for the command line: one trigger in, one brief out.

    make agent CASE=A1
    make agent TRIGGER=m-80a445803f GOAL="What must be known first?"
    make agent TRIGGER="Did commercial settle with Sithe?" AS_OF=2002-06-10

Needs nothing running except the model (Ollama, unless LLM_MODEL=test).
Like `api.py` and `worker.py`, this file builds the adapters and hands them
to the use case. Nothing imports it.
"""

import asyncio
import json
import os
import pathlib
import sys
from typing import Any

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.infrastructure import agents
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import trace_files
from utility_driven_rag_agent.gathering.interface import console
from utility_driven_rag_agent.runtime import settings

# backend/src/utility_driven_rag_agent/agent_cli.py -> the repo root.
_REPO = pathlib.Path(__file__).resolve().parents[3]


def in_repo(path: str) -> pathlib.Path:
    """Resolves a path from settings. Relative means from the repo root."""
    found = pathlib.Path(path)
    return found if found.is_absolute() else _REPO / found


def build_service(
    config: settings.Settings,
    *,
    max_steps: int | None = None,
    time_limit_seconds: float | None = None,
) -> gathering_service.GatheringService:
    """Builds the gathering use case with its real adapters.

    Args:
        config: The loaded settings.
        max_steps: Overrides `AGENT_MAX_STEPS` for this process.
        time_limit_seconds: Overrides `AGENT_TIME_LIMIT_SECONDS`.
    """
    mailbox = jsonl_mailbox.JsonlMailbox(in_repo(config.mailbox_path))
    gather_model, write_model, model_name = agents.build_models(
        config.llm_model, config.ollama_base_url
    )
    agent = agents.PydanticAIGatherer(
        mailbox,
        gather_model=gather_model,
        write_model=write_model,
        model_name=model_name,
        owner=config.mailbox_owner,
    )
    return gathering_service.GatheringService(
        mailbox,
        agent,
        trace_files.FileTraceSink(in_repo(config.runs_dir)),
        max_steps=max_steps or config.agent_max_steps,
        time_limit_seconds=(
            time_limit_seconds or config.agent_time_limit_seconds
        ),
    )


def _case(config: settings.Settings, case_id: str) -> dict[str, Any] | None:
    """One case of the answer key that sits next to the mailbox file."""
    key_path = in_repo(config.mailbox_path).parent / "answer_key.json"
    key = json.loads(key_path.read_text("utf-8"))
    for case in key["cases"]:
        if case["case_id"] == case_id:
            return case
    return None


def main() -> None:
    """Runs one trigger and prints the brief and the trace."""
    arguments = console.parse(sys.argv[1:])
    # Pydantic AI prints a banner on the first run unless told not to.
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    config = settings.load()

    trigger: str = arguments.trigger or ""
    goal: str | None = arguments.goal
    as_of: str | None = arguments.as_of
    if arguments.case:
        case = _case(config, arguments.case)
        if case is None:
            print(f"No case {arguments.case!r} in the answer key.")
            sys.exit(2)
        trigger = case["trigger_id"]
        goal = goal or case["goal"]
        as_of = as_of or case["as_of"]

    if config.llm_model == "test":
        print(
            "WARNING: LLM_MODEL is 'test'. This is the FAKE model: no "
            "network, canned answers. Set LLM_MODEL in .env for a real run."
        )
    service = build_service(
        config,
        max_steps=arguments.max_steps,
        time_limit_seconds=arguments.time_limit,
    )
    result = asyncio.run(service.run(trigger, goal=goal, as_of=as_of))
    print(console.render(result))
    sys.exit(1 if result.trace.run.stop_reason.value == "error" else 0)


if __name__ == "__main__":
    main()
