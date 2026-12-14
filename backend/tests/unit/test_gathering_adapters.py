"""The mailbox file, the Pydantic AI agent and the trace files.

No network: the agent runs on Pydantic AI's fake model.
"""

import json
import pathlib
from typing import Any

import pytest

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import agents
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import trace_files

AS_OF = "2002-06-01T00:00:00Z"


def _raw(
    message_id: str,
    sent_at: str,
    *,
    thread_id: str = "t-rates",
    body: str = "",
    quoted: str = "",
) -> dict[str, Any]:
    return {
        "id": message_id,
        "thread_id": thread_id,
        "sent_at": sent_at,
        "from": "lead@example.com",
        "to": ["client@example.com"],
        "cc": [],
        "subject": "Renewal terms",
        "body": body,
        "quoted": quoted,
        "folders": ["inbox"],
        "source_path": "x",
    }


@pytest.fixture
def mailbox(tmp_path: pathlib.Path) -> jsonl_mailbox.JsonlMailbox:
    messages = [
        _raw("m-early", "2002-01-05T10:00:00Z", body="Pipeline rates fixed."),
        _raw("m-forward", "2002-02-01T10:00:00Z", quoted="zebra capacity"),
        _raw("m-same", AS_OF, body="Pipeline rates changed at as_of."),
        _raw("m-late", "2002-07-01T10:00:00Z", body="Pipeline rates later."),
        _raw("m-other", "2002-03-01T10:00:00Z", thread_id="t-x", body="Lunch"),
    ]
    path = tmp_path / "messages.jsonl"
    path.write_text("\n".join(json.dumps(m) for m in messages) + "\n")
    return jsonl_mailbox.JsonlMailbox(path)


def _ids(result: dict[str, Any]) -> list[str]:
    items = result.get("results", result.get("messages", []))
    return [item["id"] for item in items]


def test_search_returns_only_mail_sent_before_as_of(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    found = mailbox.search("pipeline rates", 8, AS_OF)

    assert _ids(found) == ["m-early"]


def test_search_without_as_of_sees_the_whole_mailbox(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    found = mailbox.search("pipeline rates", 8, None)

    assert set(_ids(found)) == {"m-early", "m-same", "m-late"}


def test_search_reads_quoted_text_when_the_body_is_empty(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    found = mailbox.search("zebra", 5, AS_OF)

    assert _ids(found) == ["m-forward"]
    assert "zebra" in found["results"][0]["snippet"]


def test_search_keeps_to_the_limit(mailbox: jsonl_mailbox.JsonlMailbox):
    found = mailbox.search("pipeline rates", 1, None)

    assert len(found["results"]) == 1
    assert found["matches_in_mailbox"] == 3


def test_thread_returns_only_mail_sent_before_as_of_oldest_first(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    found = mailbox.thread("t-rates", AS_OF)

    assert _ids(found) == ["m-early", "m-forward"]


def test_an_unknown_thread_id_gives_an_error_the_model_can_act_on(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    found = mailbox.thread("m-early", AS_OF)

    assert "no thread" in found["error"]
    assert "thread_id" in found["hint"]


def test_find_returns_a_message_or_none(mailbox: jsonl_mailbox.JsonlMailbox):
    found = mailbox.find("m-early")

    assert found is not None and found.sender == "lead@example.com"
    assert mailbox.find("m-missing") is None


class ListSink:
    """EventSink that keeps events in memory."""

    def __init__(self) -> None:
        self.events: list[traces.RunEvent] = []

    def emit(self, event: traces.RunEvent) -> None:
        self.events.append(event)


def _agent(
    mailbox: jsonl_mailbox.JsonlMailbox, events: ListSink | None = None
) -> agents.PydanticAIGatherer:
    gather_model, write_model, name = agents.build_models("test", "unused")
    return agents.PydanticAIGatherer(
        mailbox,
        gather_model=gather_model,
        write_model=write_model,
        model_name=name,
        owner="owner@example.com",
        events=events,
    )


def _request(max_steps: int) -> gathering_service.RunRequest:
    return gathering_service.RunRequest(
        trigger="Are the pipeline rates still fixed?",
        trigger_message=None,
        goal=None,
        as_of=AS_OF,
        max_steps=max_steps,
        time_limit_seconds=60.0,
    )


async def test_a_run_gathers_with_a_tool_and_ends_with_a_typed_brief(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    outcome = await _agent(mailbox).gather(_request(max_steps=8))

    assert outcome.stop_reason is briefs.StopReason.FINISHED
    assert outcome.brief.gaps == ["The fake model reads nothing."]
    assert outcome.model == agents.FAKE_MODEL_NAME
    kinds = [(step.kind, step.name) for step in outcome.steps]
    assert kinds == [
        (traces.StepKind.MODEL, "gatherer"),
        (traces.StepKind.TOOL, "search_mail"),
        (traces.StepKind.MODEL, "gatherer"),
        (traces.StepKind.MODEL, "writer"),
    ]


async def test_every_model_step_has_tokens_and_every_step_a_latency(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    outcome = await _agent(mailbox).gather(_request(max_steps=8))

    for step in outcome.steps:
        assert step.latency_seconds >= 0
        if step.kind is traces.StepKind.MODEL:
            assert step.input_tokens > 0
            assert step.output_tokens > 0


async def test_a_tool_step_keeps_its_arguments_and_its_result(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    outcome = await _agent(mailbox).gather(_request(max_steps=8))

    tool = next(s for s in outcome.steps if s.kind is traces.StepKind.TOOL)
    assert set(tool.arguments) == {"query", "limit"}
    assert "results" in tool.result


async def test_one_allowed_step_stops_cleanly_with_a_brief_and_no_tool_call(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    outcome = await _agent(mailbox).gather(_request(max_steps=1))

    assert outcome.stop_reason is briefs.StopReason.MAX_STEPS
    assert [step.name for step in outcome.steps] == ["writer"]
    assert outcome.brief.situation


async def test_two_allowed_steps_stop_after_one_gathering_call(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    outcome = await _agent(mailbox).gather(_request(max_steps=2))

    assert outcome.stop_reason is briefs.StopReason.MAX_STEPS
    names = [step.name for step in outcome.steps]
    assert names == ["gatherer", "search_mail", "writer"]


async def test_the_baseline_reports_each_step_when_it_starts_and_ends(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    sink = ListSink()

    outcome = await _agent(mailbox, sink).gather(_request(max_steps=8))

    started, ended = traces.EventKind.STEP_STARTED, traces.EventKind.STEP
    assert [(event.kind, event.name) for event in sink.events] == [
        (started, "gatherer"),
        (ended, "gatherer"),
        (started, "search_mail"),
        (ended, "search_mail"),
        (started, "gatherer"),
        (ended, "gatherer"),
        (started, "writer"),
        (ended, "writer"),
    ]
    assert [event.seq for event in sink.events] == list(range(8))
    assert {event.agent for event in sink.events} == {"baseline"}
    finished = [event.step for event in sink.events if event.kind is ended]
    assert finished == outcome.steps


async def test_the_outcome_keeps_the_events_also_without_a_sink(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    outcome = await _agent(mailbox).gather(_request(max_steps=1))

    assert [(event.kind, event.name) for event in outcome.events] == [
        (traces.EventKind.STEP_STARTED, "writer"),
        (traces.EventKind.STEP, "writer"),
    ]


async def test_the_trace_file_holds_the_events_of_the_run(
    mailbox: jsonl_mailbox.JsonlMailbox, tmp_path: pathlib.Path
):
    service = gathering_service.GatheringService(
        mailbox,
        _agent(mailbox),
        trace_files.FileTraceSink(tmp_path / "runs"),
        max_steps=8,
        time_limit_seconds=60.0,
    )

    result = await service.run("Are the pipeline rates still fixed?")

    saved = json.loads(pathlib.Path(result.trace_path).read_text("utf-8"))
    assert len(saved["events"]) == 8
    assert saved["events"][0]["kind"] == "step_started"


def test_a_trace_written_before_events_existed_still_loads():
    old = {
        "run_id": "20261204T174341Z-d0f9fddb",
        "started_at": "2026-12-04T17:43:41+00:00",
        "trigger": "m-1",
        "trigger_id": "m-1",
        "goal": None,
        "steps": [],
        "brief": {
            "situation": "s",
            "evidence": [],
            "conflicts": [],
            "gaps": [],
            "uncertain": [],
        },
        "run": {
            "run_id": "20261204T174341Z-d0f9fddb",
            "model": "gemma4-e4b-8k",
            "stop_reason": "finished",
            "stop_detail": "",
            "model_calls": 2,
            "tool_calls": 0,
            "input_tokens": 1,
            "output_tokens": 1,
            "seconds": 1.0,
            "max_steps": 8,
            "time_limit_seconds": 120.0,
            "as_of": None,
            "returned_ids": [],
            "late_ids": [],
            "dropped_ids": [],
            "dropped_items": 0,
        },
    }

    trace = traces.Trace.model_validate(old)

    assert trace.events == []


async def test_the_trace_file_is_written_as_json_under_the_run_id(
    mailbox: jsonl_mailbox.JsonlMailbox, tmp_path: pathlib.Path
):
    service = gathering_service.GatheringService(
        mailbox,
        _agent(mailbox),
        trace_files.FileTraceSink(tmp_path / "runs"),
        max_steps=8,
        time_limit_seconds=60.0,
    )

    result = await service.run("Are the pipeline rates still fixed?")

    written = tmp_path / "runs" / result.trace.run_id / "trace.json"
    assert result.trace_path == str(written)
    saved = json.loads(written.read_text("utf-8"))
    assert saved["run"]["stop_reason"] == "finished"
    assert [step["kind"] for step in saved["steps"]].count("model") == 3
