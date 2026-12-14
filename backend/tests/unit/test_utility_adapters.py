"""The utility agent's two model calls and its mailbox port.

No network: both calls run on Pydantic AI's fake model.
"""

import json
import pathlib
from typing import Any

import pydantic_ai
from pydantic_ai.models import test as test_models
import pytest

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import utility_loop
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import scoring
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import utility_adapters

OWNER = "owner@example.com"
AS_OF = "2002-06-01T00:00:00Z"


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


@pytest.fixture
def mailbox(tmp_path: pathlib.Path) -> jsonl_mailbox.JsonlMailbox:
    messages = [
        _raw("m-rates", "2002-01-05T10:00:00Z", "Pipeline rates changed."),
        _raw("m-lunch", "2002-02-01T10:00:00Z", "Lunch on Friday?"),
        _raw("m-late", "2002-07-01T10:00:00Z", "Pipeline rates later."),
    ]
    path = tmp_path / "messages.jsonl"
    path.write_text("\n".join(json.dumps(m) for m in messages) + "\n")
    return jsonl_mailbox.JsonlMailbox(path)


def _request(trigger: str = "pipeline rates") -> gathering_service.RunRequest:
    return gathering_service.RunRequest(
        trigger=trigger,
        trigger_message=None,
        goal=None,
        as_of=AS_OF,
        max_steps=8,
        time_limit_seconds=30.0,
    )


def _broken() -> test_models.TestModel:
    return test_models.TestModel(
        custom_output_text="not json",
        profile=pydantic_ai.ModelProfile(supports_json_schema_output=True),
    )


def _agent(
    mailbox: jsonl_mailbox.JsonlMailbox, read: Any, write: Any
) -> utility_loop.UtilityAgent:
    return utility_loop.UtilityAgent(
        owner=OWNER,
        reader=utility_adapters.PydanticAIReader(read, owner=OWNER),
        lookups=utility_adapters.MailboxLookups(mailbox),
        writer=utility_adapters.PydanticAIWriter(write, owner=OWNER),
        clock=utility_adapters.MonotonicClock(),
        config=scoring.ScoringConfig(),
        model_name="fake",
    )


async def test_the_reader_returns_a_typed_reading_and_one_model_step():
    read, _, _ = utility_adapters.build_models("test", "")
    reader = utility_adapters.PydanticAIReader(read, owner=OWNER)

    result = await reader.read(_request())

    assert result.reading is not None
    assert result.reading.state.likelihood is needs.Level.MEDIUM
    assert result.reading.commitments.likelihood is needs.Level.NONE
    assert result.step.kind is traces.StepKind.MODEL
    assert result.step.name == utility_loop.READER
    assert result.step.input_tokens > 0


async def test_a_reader_whose_output_is_not_valid_gives_no_reading():
    reader = utility_adapters.PydanticAIReader(_broken(), owner=OWNER)

    result = await reader.read(_request())

    assert result.reading is None
    assert "error" in result.step.result
    assert result.detail


async def test_the_writer_returns_a_typed_brief_and_one_model_step():
    _, write, _ = utility_adapters.build_models("test", "")
    writer = utility_adapters.PydanticAIWriter(write, owner=OWNER)
    ask = utility_loop.WriteRequest(
        request=_request(), items=[], uncovered=[], seconds_left=10.0
    )

    result = await writer.write(ask)

    assert isinstance(result.brief, briefs.Brief)
    assert result.step.name == utility_loop.WRITER
    assert result.step.output_tokens > 0


async def test_a_writer_whose_output_is_not_valid_gives_no_brief():
    writer = utility_adapters.PydanticAIWriter(_broken(), owner=OWNER)
    ask = utility_loop.WriteRequest(
        request=_request(), items=[], uncovered=[], seconds_left=10.0
    )

    result = await writer.write(ask)

    assert result.brief is None
    assert "error" in result.step.result


def test_the_writer_is_shown_items_and_what_was_not_found():
    item = utility_loop.WriteItem(
        id="m-rates",
        date="2002-01-05",
        sender="lead@example.com",
        subject="Renewal terms",
        need=needs.NeedKind.STATE,
        text="Pipeline rates changed.",
    )
    ask = utility_loop.WriteRequest(
        request=_request(),
        items=[item],
        uncovered=[needs.NeedKind.COMMITMENTS],
        seconds_left=10.0,
    )

    prompt = utility_adapters.write_prompt(ask)

    assert "MESSAGE m-rates, sent 2002-01-05" in prompt
    assert "Pipeline rates changed." in prompt
    assert "LOOKED FOR AND NOT FOUND: earlier commitments." in prompt


def test_the_writer_is_told_when_nothing_was_returned():
    ask = utility_loop.WriteRequest(
        request=_request(), items=[], uncovered=[], seconds_left=10.0
    )

    prompt = utility_adapters.write_prompt(ask)

    assert "RETURNED BY THE LOOKUP TOOL: nothing." in prompt
    assert "NOT FOUND" not in prompt


async def test_a_run_on_the_fake_model_takes_mail_from_the_real_mailbox(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    read, write, _ = utility_adapters.build_models("test", "")

    outcome = await _agent(mailbox, read, write).gather(_request())

    assert outcome.agent == utility_loop.AGENT_NAME
    assert outcome.scoring == scoring.ScoringConfig().digest()
    assert outcome.returned_ids == ["m-rates"]
    assert outcome.stop_reason is briefs.StopReason.FINISHED
    assert [step.name for step in outcome.steps][0] == utility_loop.READER
    assert [step.name for step in outcome.steps][-1] == utility_loop.WRITER


async def test_a_failed_reading_still_gathers(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    _, write, _ = utility_adapters.build_models("test", "")

    outcome = await _agent(mailbox, _broken(), write).gather(_request())

    assert outcome.returned_ids == ["m-rates"]
