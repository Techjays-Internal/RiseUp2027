"""Temporal worker. Composition root for everything that runs in workflows.

Register the workflows and activities of every context in `build_worker`,
and build the activities with their real dependencies in `run`.
"""

import asyncio
import datetime
import signal

import temporalio.client
import temporalio.worker

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.infrastructure import case_files
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import utility_adapters
from utility_driven_rag_agent.gathering.infrastructure.temporal import (
    activities as gathering_activities,
)
from utility_driven_rag_agent.gathering.infrastructure.temporal import (
    workflows as gathering_workflows,
)
from utility_driven_rag_agent.runtime import observability
from utility_driven_rag_agent.runtime import settings
from utility_driven_rag_agent.runtime import temporal_client
from utility_driven_rag_agent.system.infrastructure.temporal import activities
from utility_driven_rag_agent.system.infrastructure.temporal import workflows


def build_worker(
    client: temporalio.client.Client,
    task_queue: str,
    *,
    ping_activities: activities.PingActivities,
    gathering: gathering_activities.GatheringActivities,
) -> temporalio.worker.Worker:
    """Builds a worker that knows every workflow and activity.

    Does no I/O of its own, so tests call it with activities built on fakes.

    Args:
        client: The connected Temporal client.
        task_queue: The queue to listen on.
        ping_activities: The ping activities, already given what they need.
        gathering: The comparison's activities, the same way.
    """
    return temporalio.worker.Worker(
        client,
        task_queue=task_queue,
        workflows=[
            workflows.PingWorkflow,
            gathering_workflows.ComparisonWorkflow,
        ],
        activities=[
            ping_activities.answer_ping,
            gathering.prepare,
            gathering.run_baseline,
            gathering.read_situation,
            gathering.find_candidates,
            gathering.find_duplicates,
            gathering.write_brief,
            gathering.finish_run,
            gathering.compare,
        ],
    )


def build_gathering(
    config: settings.Settings,
) -> gathering_activities.GatheringActivities:
    """Builds the comparison's activities with their real adapters.

    Reads the mailbox file, the golden set and, if there is one, the
    embedding index. Connects to nothing.
    """
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    read_model, write_model, model_name = utility_adapters.build_models(
        config.llm_model, config.ollama_base_url
    )
    owner = config.mailbox_owner
    return gathering_activities.GatheringActivities(
        service=agent_cli.build_service(config, agent=agent_cli.BASELINE),
        build_baseline=lambda events: agent_cli.build_agent(
            config, mailbox, agent_cli.BASELINE, events
        ),
        reader=utility_adapters.PydanticAIReader(read_model, owner=owner),
        lookups=utility_adapters.MailboxLookups(mailbox),
        writer=utility_adapters.PydanticAIWriter(write_model, owner=owner),
        search=agent_cli.build_reference_search(config, mailbox),
        store=mailbox,
        cases=case_files.load_cases(agent_cli.in_repo(config.cases_path)),
        owner=owner,
        model=model_name,
        context_tokens=config.llm_context_tokens,
        embed_model=config.embed_model,
    )


async def run() -> None:
    """Runs the worker until the process gets SIGINT or SIGTERM."""
    config = settings.load()
    observability.configure("utility-driven-rag-agent-worker")
    client = await temporal_client.connect(config)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signal_number, stop.set)

    worker = build_worker(
        client,
        config.temporal_task_queue,
        ping_activities=activities.PingActivities(clock=_utc_now),
        gathering=build_gathering(config),
    )
    async with worker:
        await stop.wait()


def main() -> None:
    """Entry point of the `worker` command."""
    asyncio.run(run())


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)
