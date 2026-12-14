"""Runs the real workflow, activity and runner on Temporal's test server.

The first run downloads the test server binary.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
import datetime
import pathlib
import tempfile

from pydantic_ai.durable_exec import temporal as pai_temporal
import pytest
import temporalio.client
import temporalio.testing
import temporalio.worker

from utility_driven_rag_agent import worker
from utility_driven_rag_agent.runtime import settings
from utility_driven_rag_agent.shared import errors
from utility_driven_rag_agent.system.domain import ping
from utility_driven_rag_agent.system.infrastructure.temporal import activities
from utility_driven_rag_agent.system.infrastructure.temporal import runner

_TASK_QUEUE = "test-pings"
_HELLO = ping.PingRequest(message="hello")
_NOW = datetime.datetime(2026, 12, 4, 12, 0, tzinfo=datetime.UTC)


def _empty_gathering() -> settings.Settings:
    # A worker registers every context. The pings need none of this.
    folder = pathlib.Path(tempfile.mkdtemp())
    (folder / "messages.jsonl").write_text("")
    return settings.Settings(
        llm_model="test",
        embed_model="test",
        mailbox_path=str(folder / "messages.jsonl"),
        runs_dir=str(folder / "runs"),
        index_dir=str(folder / "index"),
        cases_path=str(folder / "cases.jsonl"),
    )


def _worker(
    env: temporalio.testing.WorkflowEnvironment,
    clock: Callable[[], datetime.datetime] = lambda: _NOW,
) -> temporalio.worker.Worker:
    return worker.build_worker(
        env.client,
        _TASK_QUEUE,
        ping_activities=activities.PingActivities(clock=clock),
        gathering=worker.build_gathering(_empty_gathering()),
    )


async def _wait_until_not_running(
    ping_runner: runner.TemporalPingRunner, ping_id: str
) -> ping.Ping:
    async with asyncio.timeout(10):
        while True:
            found = await ping_runner.fetch(ping_id)
            if found.status != ping.PingStatus.RUNNING:
                return found
            await asyncio.sleep(0.1)


@pytest.fixture
async def env() -> AsyncIterator[temporalio.testing.WorkflowEnvironment]:
    environment = (
        await temporalio.testing.WorkflowEnvironment.start_time_skipping(
            plugins=[pai_temporal.PydanticAIPlugin()]
        )
    )
    async with environment:
        yield environment


@pytest.fixture
def ping_runner(
    env: temporalio.testing.WorkflowEnvironment,
) -> runner.TemporalPingRunner:
    return runner.TemporalPingRunner(lambda: env.client, _TASK_QUEUE)


async def test_a_started_ping_completes_with_its_pong(
    env: temporalio.testing.WorkflowEnvironment,
    ping_runner: runner.TemporalPingRunner,
):
    async with _worker(env):
        await ping_runner.start("ping-1", _HELLO)
        await env.client.get_workflow_handle("ping-1").result()

        found = await ping_runner.fetch("ping-1")

    assert found == ping.Ping(
        id="ping-1",
        status=ping.PingStatus.COMPLETED,
        pong=ping.Pong(reply="pong: hello", answered_at=_NOW),
    )


async def test_a_ping_is_running_until_a_worker_picks_it_up(
    ping_runner: runner.TemporalPingRunner,
):
    await ping_runner.start("ping-2", _HELLO)

    found = await ping_runner.fetch("ping-2")

    assert found == ping.Ping(
        id="ping-2", status=ping.PingStatus.RUNNING, pong=None
    )


async def test_a_terminated_ping_is_reported_as_failed(
    env: temporalio.testing.WorkflowEnvironment,
    ping_runner: runner.TemporalPingRunner,
):
    await ping_runner.start("ping-3", _HELLO)
    await env.client.get_workflow_handle("ping-3").terminate()

    found = await ping_runner.fetch("ping-3")

    assert found == ping.Ping(
        id="ping-3", status=ping.PingStatus.FAILED, pong=None
    )


async def test_a_ping_no_worker_picks_up_fails_after_its_time_limit(
    env: temporalio.testing.WorkflowEnvironment,
):
    # A real one-second limit: the test server does not skip time while a
    # workflow waits for a worker.
    impatient_runner = runner.TemporalPingRunner(
        lambda: env.client,
        _TASK_QUEUE,
        run_timeout=datetime.timedelta(seconds=1),
    )
    await impatient_runner.start("ping-4", _HELLO)

    found = await _wait_until_not_running(impatient_runner, "ping-4")

    assert found == ping.Ping(
        id="ping-4", status=ping.PingStatus.FAILED, pong=None
    )


async def test_a_ping_whose_activity_keeps_failing_gives_up_after_3_attempts(
    env: temporalio.testing.WorkflowEnvironment,
    ping_runner: runner.TemporalPingRunner,
):
    attempts = 0

    def broken_clock() -> datetime.datetime:
        nonlocal attempts
        attempts += 1
        raise RuntimeError("The clock is broken.")

    async with _worker(env, clock=broken_clock):
        await ping_runner.start("ping-5", _HELLO)
        with pytest.raises(temporalio.client.WorkflowFailureError):
            await env.client.get_workflow_handle("ping-5").result()

        found = await ping_runner.fetch("ping-5")

    assert attempts == 3
    assert found.status == ping.PingStatus.FAILED


async def test_fetching_an_unknown_ping_raises_not_found(
    ping_runner: runner.TemporalPingRunner,
):
    with pytest.raises(errors.NotFoundError):
        await ping_runner.fetch("ping-that-was-never-started")


async def test_fetching_a_workflow_that_is_not_a_ping_raises_not_found(
    env: temporalio.testing.WorkflowEnvironment,
    ping_runner: runner.TemporalPingRunner,
):
    await env.client.start_workflow(
        "SomeOtherWorkflow", id="not-a-ping", task_queue=_TASK_QUEUE
    )

    with pytest.raises(errors.NotFoundError):
        await ping_runner.fetch("not-a-ping")
