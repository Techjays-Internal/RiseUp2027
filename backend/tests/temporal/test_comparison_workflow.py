"""Runs the real comparison workflow on Temporal's test server.

Fake model, fake embedder, a mailbox of five messages. No network.
"""

from collections.abc import AsyncIterator
import datetime
import json
import pathlib
from typing import Any

from pydantic_ai.durable_exec import temporal as pai_temporal
import pytest
import temporalio.client
import temporalio.testing
import temporalio.worker

from utility_driven_rag_agent import worker
from utility_driven_rag_agent.gathering.application import comparison_service
from utility_driven_rag_agent.gathering.domain import comparisons
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure.temporal import runner
from utility_driven_rag_agent.runtime import settings
from utility_driven_rag_agent.shared import errors
from utility_driven_rag_agent.system.infrastructure.temporal import activities

_TASK_QUEUE = "test-comparisons"
_NOW = datetime.datetime(2026, 12, 5, 12, 0, tzinfo=datetime.UTC)
OWNER = "owner@example.com"


def _raw(message_id: str, sent_at: str, body: str) -> dict[str, Any]:
    return {
        "id": message_id,
        "thread_id": f"t-{message_id}",
        "sent_at": sent_at,
        "from": "lead@example.com",
        "to": [OWNER],
        "cc": [],
        "subject": "Renewal terms",
        "body": body,
        "quoted": "",
        "folders": ["inbox"],
        "source_path": "x",
    }


MESSAGES = [
    _raw("m-rates", "2002-01-05T10:00:00Z", "Pipeline rates changed."),
    _raw("m-lunch", "2002-02-01T10:00:00Z", "Lunch on Friday?"),
    _raw("m-trigger", "2002-05-01T10:00:00Z", "Pipeline rates changed again."),
    _raw("m-late", "2002-07-01T10:00:00Z", "Pipeline rates later."),
]

CASE = grading.Case(
    case_id="T1",
    behaviour="A",
    trigger_id="m-trigger",
    as_of="2002-05-01T10:00:00Z",
    goal="What must be known about the rates?",
    critical_ids=["m-rates"],
    critical_groups=[["m-rates"]],
    superseded_ids=[],
    noise_ids=["m-lunch"],
    expect_gap=False,
    expect_conflict=False,
    expect_no_gathering=False,
    quotes={},
    verified_by="test",
    notes="",
)


@pytest.fixture
def config(tmp_path: pathlib.Path) -> settings.Settings:
    mailbox = tmp_path / "messages.jsonl"
    mailbox.write_text("\n".join(json.dumps(m) for m in MESSAGES) + "\n")
    cases = tmp_path / "cases.jsonl"
    cases.write_text(CASE.model_dump_json() + "\n")
    return settings.Settings(
        llm_model="test",
        embed_model="test",
        mailbox_path=str(mailbox),
        mailbox_owner=OWNER,
        runs_dir=str(tmp_path / "runs"),
        index_dir=str(tmp_path / "index"),
        cases_path=str(cases),
    )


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
def comparison_runner(
    env: temporalio.testing.WorkflowEnvironment,
) -> runner.TemporalComparisonRunner:
    return runner.TemporalComparisonRunner(lambda: env.client, _TASK_QUEUE)


def _worker(
    env: temporalio.testing.WorkflowEnvironment, config: settings.Settings
) -> temporalio.worker.Worker:
    return worker.build_worker(
        env.client,
        _TASK_QUEUE,
        ping_activities=activities.PingActivities(clock=lambda: _NOW),
        gathering=worker.build_gathering(config),
    )


async def _finished(
    env: temporalio.testing.WorkflowEnvironment,
    comparison_runner: runner.TemporalComparisonRunner,
    request: comparisons.ComparisonRequest,
    name: str,
) -> comparison_service.Comparison:
    await comparison_runner.start(name, request)
    await env.client.get_workflow_handle(name).result()
    return await comparison_runner.fetch(name, 0)


async def test_a_comparison_runs_the_baseline_then_the_utility_agent(
    env: temporalio.testing.WorkflowEnvironment,
    comparison_runner: runner.TemporalComparisonRunner,
    config: settings.Settings,
):
    request = comparisons.ComparisonRequest(case_id="T1")

    async with _worker(env, config):
        found = await _finished(env, comparison_runner, request, "c-1")

    progress = found.progress
    assert found.status is comparisons.ComparisonStatus.COMPLETED
    assert progress.phase is comparisons.Phase.DONE
    assert progress.case_id == "T1"
    assert progress.request is not None
    assert progress.request.trigger == "m-trigger"
    agents = [event.agent for event in progress.events]
    assert set(agents) == {"baseline", "utility"}
    assert agents == sorted(agents)
    assert progress.next_cursor == len(progress.events)


async def test_each_agent_keeps_its_own_event_order_without_gaps(
    env: temporalio.testing.WorkflowEnvironment,
    comparison_runner: runner.TemporalComparisonRunner,
    config: settings.Settings,
):
    request = comparisons.ComparisonRequest(case_id="T1")

    async with _worker(env, config):
        found = await _finished(env, comparison_runner, request, "c-2")

    for agent in ("baseline", "utility"):
        numbers = [e.seq for e in found.progress.events if e.agent == agent]
        assert numbers == list(range(len(numbers)))


async def test_both_runs_are_finished_graded_and_written_to_trace_files(
    env: temporalio.testing.WorkflowEnvironment,
    comparison_runner: runner.TemporalComparisonRunner,
    config: settings.Settings,
):
    request = comparisons.ComparisonRequest(case_id="T1")

    async with _worker(env, config):
        found = await _finished(env, comparison_runner, request, "c-3")

    baseline, utility = found.progress.baseline, found.progress.utility
    assert baseline is not None
    assert utility is not None
    assert baseline.agent == "baseline"
    assert utility.agent == "utility"
    assert baseline.run.run_id != utility.run.run_id
    assert baseline.grade is not None
    assert utility.grade is not None
    assert utility.run.returned_ids == ["m-rates"]
    assert pathlib.Path(baseline.trace_path).is_file()
    assert pathlib.Path(utility.trace_path).is_file()


async def test_the_utility_steps_are_separate_activities_with_events(
    env: temporalio.testing.WorkflowEnvironment,
    comparison_runner: runner.TemporalComparisonRunner,
    config: settings.Settings,
):
    request = comparisons.ComparisonRequest(case_id="T1")

    async with _worker(env, config):
        found = await _finished(env, comparison_runner, request, "c-4")
        history = await env.client.get_workflow_handle("c-4").fetch_history()

    scheduled = [
        event.activity_task_scheduled_event_attributes.activity_type.name
        for event in history.events
        if event.HasField("activity_task_scheduled_event_attributes")
    ]
    assert scheduled[:2] == ["prepare", "run_baseline"]
    assert "read_situation" in scheduled
    assert "find_candidates" in scheduled
    assert "write_brief" in scheduled
    assert scheduled[-1] == "compare"
    kinds = {e.kind for e in found.progress.events if e.agent == "utility"}
    assert traces.EventKind.READING_FINISHED in kinds
    assert traces.EventKind.ITEM_TAKEN in kinds


async def test_the_proof_table_ranks_what_the_case_names(
    env: temporalio.testing.WorkflowEnvironment,
    comparison_runner: runner.TemporalComparisonRunner,
    config: settings.Settings,
):
    request = comparisons.ComparisonRequest(case_id="T1")

    async with _worker(env, config):
        found = await _finished(env, comparison_runner, request, "c-5")

    proof = found.progress.proof
    assert proof is not None
    # No index was built in this test, so nothing is said about semantics.
    assert proof.semantic_model is None
    by_id = {row.message_id: row for row in proof.rows}
    assert by_id["m-rates"].role is comparisons.Role.CRITICAL
    assert by_id["m-rates"].rank.text_rank == 1
    assert by_id["m-rates"].utility.retrieved is True
    assert by_id["m-lunch"].role is comparisons.Role.NOISE
    assert by_id["m-lunch"].rank.search_would_miss is None


async def test_a_cursor_returns_only_the_events_after_it(
    env: temporalio.testing.WorkflowEnvironment,
    comparison_runner: runner.TemporalComparisonRunner,
    config: settings.Settings,
):
    request = comparisons.ComparisonRequest(trigger="pipeline rates")

    async with _worker(env, config):
        whole = await _finished(env, comparison_runner, request, "c-6")
        rest = await comparison_runner.fetch("c-6", 3)

    assert rest.progress.events == whole.progress.events[3:]
    assert rest.progress.next_cursor == whole.progress.next_cursor
    assert whole.progress.case_id is None
    assert whole.progress.baseline is not None
    assert whole.progress.baseline.grade is None


async def test_a_comparison_no_worker_picks_up_is_running_and_says_so(
    comparison_runner: runner.TemporalComparisonRunner,
):
    request = comparisons.ComparisonRequest(trigger="pipeline rates")
    await comparison_runner.start("c-7", request)

    found = await comparison_runner.fetch("c-7", 0)

    assert found.status is comparisons.ComparisonStatus.RUNNING
    assert found.progress.events == []
    assert "worker" in found.progress.error


async def test_fetching_an_unknown_comparison_raises_not_found(
    comparison_runner: runner.TemporalComparisonRunner,
):
    with pytest.raises(errors.NotFoundError):
        await comparison_runner.fetch("never-started", 0)
