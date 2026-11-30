"""Temporal worker. Composition root for everything that runs in workflows.

Register the workflows and activities of every context in `build_worker`,
and build the activities with their real dependencies in `run`.
"""

import asyncio
import datetime
import signal

import temporalio.client
import temporalio.worker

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
) -> temporalio.worker.Worker:
    """Builds a worker that knows every workflow and activity.

    Does no I/O of its own, so tests call it with activities built on fakes.

    Args:
        client: The connected Temporal client.
        task_queue: The queue to listen on.
        ping_activities: The ping activities, already given what they need.
    """
    return temporalio.worker.Worker(
        client,
        task_queue=task_queue,
        workflows=[workflows.PingWorkflow],
        activities=[ping_activities.answer_ping],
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
    )
    async with worker:
        await stop.wait()


def main() -> None:
    """Entry point of the `worker` command."""
    asyncio.run(run())


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)
