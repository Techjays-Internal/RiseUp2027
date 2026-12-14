"""The guided loop without a real model: its arithmetic and its limits.

    cd backend
    uv run pytest -c pyproject.toml ../spikes/guided/test_guided.py -q

The loop runs on a scripted model (Pydantic AI's FunctionModel) over a
small mailbox made for the test.
"""

import json
import pathlib
import sys
from typing import Any

from pydantic_ai import messages as pai_messages
from pydantic_ai.models import function as function_model
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import agent as guided  # noqa: E402
import ledger as ledgers  # noqa: E402

from utility_driven_rag_agent.gathering.application import (  # noqa: E402
    gathering_service,
)
from utility_driven_rag_agent.gathering.domain import briefs  # noqa: E402
from utility_driven_rag_agent.gathering.domain import candidates  # noqa: E402
from utility_driven_rag_agent.gathering.domain import needs  # noqa: E402
from utility_driven_rag_agent.gathering.domain import scoring  # noqa: E402
from utility_driven_rag_agent.gathering.domain import traces  # noqa: E402
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    agents,
)
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    jsonl_mailbox,
)
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    utility_adapters,
)

OWNER = "owner@example.com"
AS_OF = "2002-06-01T00:00:00Z"
CONFIG = scoring.ScoringConfig()
NUMBERS = ledgers.Numbers()
REQUESTS = needs.NeedKind.REQUESTS
STATE = needs.NeedKind.STATE


def _states(**levels: needs.Level) -> list[needs.NeedState]:
    nothing = needs.NeedReading(likelihood=needs.Level.NONE, queries=[])
    fields = {kind.value: nothing for kind in needs.NeedKind}
    for name, found in levels.items():
        fields[name] = needs.NeedReading(likelihood=found, queries=[])
    reading = needs.Reading(situation="A test.", **fields)
    return scoring.start(reading, {}, CONFIG)


def _hit(message_id: str, thread_id: str = "") -> candidates.Hit:
    return candidates.Hit(
        id=message_id,
        thread_id=thread_id or f"t-{message_id}",
        sent_at="2002-03-01T00:00:00Z",
        sender=OWNER,
        subject=f"Subject of {message_id}",
        view="Will you use my name as the contact?",
        share={kind: 1.0 for kind in needs.NeedKind},
        cue={
            kind: candidates.Cue.NEW
            for kind in (needs.NeedKind.COMMITMENTS, REQUESTS, STATE)
        },
        shares_person=True,
        owner_involved=True,
        recipients=1,
        new_chars=40,
        figures=[],
    )


def _state(book: ledgers.Ledger, kind: needs.NeedKind) -> needs.NeedState:
    return next(state for state in book.states if state.kind is kind)


def test_a_judgment_corrects_a_need_the_first_reading_rated_none():
    # The A1 failure: requests were rated none, and the mail is a request.
    book = ledgers.Ledger(_states(state=needs.Level.MEDIUM), CONFIG, NUMBERS)
    row = book.offer(_hit("m-request"), ledgers.KEYWORD)
    assert row.need is STATE
    assert _state(book, REQUESTS).likelihood == 0

    assert book.keep("m-request", REQUESTS, "high")

    assert _state(book, REQUESTS).likelihood == pytest.approx(0.8)
    assert _state(book, REQUESTS).coverage == pytest.approx(0.8)
    assert _state(book, STATE).coverage == 0


def test_keeping_twice_changes_nothing_the_second_time():
    book = ledgers.Ledger(_states(state=needs.Level.HIGH), CONFIG, NUMBERS)
    book.offer(_hit("m-one"), ledgers.KEYWORD)
    book.keep("m-one", STATE, "medium")

    assert not book.keep("m-one", STATE, "high")

    assert _state(book, STATE).coverage == pytest.approx(0.5)
    assert book.kept == ["m-one"]


def test_a_message_never_offered_cannot_be_kept():
    book = ledgers.Ledger(_states(state=needs.Level.HIGH), CONFIG, NUMBERS)
    with pytest.raises(KeyError):
        book.keep("m-unknown", STATE, "high")


def test_the_first_estimate_is_the_one_remembered():
    book = ledgers.Ledger(_states(state=needs.Level.HIGH), CONFIG, NUMBERS)
    first = book.offer(_hit("m-one", "t-same"), ledgers.KEYWORD)
    book.offer(_hit("m-two", "t-same"), ledgers.KEYWORD)
    book.keep("m-two", STATE, "high")

    # After a message of its thread is kept, m-one is worth less.
    later = book.offer(_hit("m-one", "t-same"), ledgers.THREAD)

    assert later.score < first.score
    offer = next(o for o in book.report() if o.id == "m-one")
    assert offer.estimate == pytest.approx(first.score)
    assert offer.via == ledgers.KEYWORD


def test_advice_is_to_stop_when_nothing_is_needed():
    book = ledgers.Ledger(_states(), CONFIG, NUMBERS)
    advice = book.advice()
    assert advice.stop
    assert "Nothing from earlier mail" in advice.text


def test_advice_names_the_open_need_and_the_best_unread_message():
    book = ledgers.Ledger(_states(state=needs.Level.HIGH), CONFIG, NUMBERS)
    book.offer(_hit("m-one"), ledgers.KEYWORD)

    advice = book.advice()

    assert not advice.stop
    assert "state still matters (high) and is 0% covered" in advice.text
    assert "m-one" in advice.text


def test_advice_is_to_stop_once_the_need_is_covered():
    book = ledgers.Ledger(_states(state=needs.Level.MEDIUM), CONFIG, NUMBERS)
    for name in ("m-one", "m-two", "m-three"):
        book.offer(_hit(name), ledgers.KEYWORD)
        book.open(name)
        book.keep(name, STATE, "high")

    # 0.5 x 6 x (1 - 0.992) x 0.5 is far below the cost of a lookup.
    assert book.advice().stop


def test_an_opened_message_is_no_longer_the_best_unread():
    book = ledgers.Ledger(_states(state=needs.Level.HIGH), CONFIG, NUMBERS)
    book.offer(_hit("m-one"), ledgers.KEYWORD)
    book.open("m-one")
    assert book.best_unread() is None


# The loop, on a scripted model.


def _raw(
    message_id: str, sent_at: str, *, thread: str, body: str
) -> dict[str, Any]:
    return {
        "id": message_id,
        "thread_id": thread,
        "sent_at": sent_at,
        "from": "lead@example.com",
        "to": [OWNER],
        "cc": [],
        "subject": "Capacity release",
        "body": body,
        "quoted": "",
        "folders": ["inbox"],
        "source_path": "x",
    }


@pytest.fixture
def mailbox(tmp_path: pathlib.Path) -> jsonl_mailbox.JsonlMailbox:
    filler = "The capacity release for Boston Gas is discussed here. " * 10
    messages = [
        _raw(
            f"m-{number:02d}",
            f"2002-0{1 + number % 5}-1{number % 9}T10:00:00Z",
            thread=f"t-{number % 4}",
            body=f"{filler} Note {number}.",
        )
        for number in range(30)
    ]
    messages.append(_raw("m-late", AS_OF, thread="t-0", body=filler))
    path = tmp_path / "messages.jsonl"
    path.write_text("\n".join(json.dumps(m) for m in messages), "utf-8")
    return jsonl_mailbox.JsonlMailbox(path)


def _request(max_steps: int = 8) -> gathering_service.RunRequest:
    return gathering_service.RunRequest(
        trigger="Is the capacity release for Boston Gas posted?",
        trigger_message=None,
        goal=None,
        as_of=AS_OF,
        max_steps=max_steps,
        time_limit_seconds=60.0,
    )


def _agent(
    mailbox: jsonl_mailbox.JsonlMailbox,
    script: function_model.FunctionDef,
    *,
    context_tokens: int = 8192,
    first_look: guided.FirstLook | None = None,
    first_look_in: str = guided.OPENING,
) -> guided.GuidedGatherer:
    read_model, write_model, name = utility_adapters.build_models("test", "")
    return guided.GuidedGatherer(
        mailbox,
        read_model=read_model,
        gather_model=function_model.FunctionModel(script),
        write_model=write_model,
        model_name=name,
        owner=OWNER,
        context_tokens=context_tokens,
        first_look=first_look,
        first_look_in=first_look_in,
    )


def _call(tool: str, **arguments: Any) -> pai_messages.ModelResponse:
    return pai_messages.ModelResponse(
        parts=[pai_messages.ToolCallPart(tool, arguments)]
    )


def _always_search(
    messages: list[pai_messages.ModelMessage], info: function_model.AgentInfo
) -> pai_messages.ModelResponse:
    return _call("search_mail", query=f"capacity release {len(messages)}")


def _tool_steps(outcome: gathering_service.RunOutcome, name: str) -> list[Any]:
    return [
        step
        for step in outcome.steps
        if step.kind is traces.StepKind.TOOL and step.name == name
    ]


async def test_a_model_that_never_stops_is_stopped_at_the_step_limit(mailbox):
    outcome = await _agent(mailbox, _always_search).gather(_request(5))

    model_steps = [s for s in outcome.steps if s.kind is traces.StepKind.MODEL]
    # The reader, three gathering calls, the writer.
    assert [step.name for step in model_steps] == [
        "reader",
        "gatherer",
        "gatherer",
        "gatherer",
        "writer",
    ]
    assert outcome.stop_reason is briefs.StopReason.MAX_STEPS
    assert outcome.agent == "guided"
    assert {event.agent for event in outcome.events} == {"guided"}


async def test_no_tool_returns_mail_dated_at_or_after_as_of(mailbox):
    outcome = await _agent(mailbox, _always_search).gather(_request(4))
    assert outcome.returned_ids
    assert "m-late" not in outcome.returned_ids


async def test_a_full_context_shortens_results_and_ends_gathering(mailbox):
    # Room for the first prompt and about one result, no more.
    agent = _agent(mailbox, _always_search, context_tokens=3100)

    outcome = await agent.gather(_request(8))

    searches = _tool_steps(outcome, "search_mail")
    assert any(step.result.get("left_out_to_fit") for step in searches)
    assert outcome.stop_reason is briefs.StopReason.BUDGET
    assert "context" in outcome.stop_detail
    assert len(searches) < 6


def _first_result(messages: list[pai_messages.ModelMessage]) -> dict[str, Any]:
    return next(
        part.content["results"][0]
        for message in messages
        for part in message.parts
        if isinstance(part, pai_messages.ToolReturnPart)
        and part.tool_name == "search_mail"
    )


async def test_keep_counts_only_after_the_message_was_read(mailbox):
    def script(
        messages: list[pai_messages.ModelMessage],
        info: function_model.AgentInfo,
    ) -> pai_messages.ModelResponse:
        turn = sum(
            1 for m in messages if isinstance(m, pai_messages.ModelResponse)
        )
        if turn == 0:
            return _call("search_mail", query="capacity release Boston Gas")
        if turn == 1:
            # An id no tool returned.
            return _call(
                "keep",
                message_ids=["m-invented"],
                need="state",
                strength="high",
            )
        if turn in (2, 3):
            # First with only its snippet seen, then again after its text.
            return _call(
                "keep",
                message_ids=[_first_result(messages)["id"]],
                need="requests",
                strength="high",
            )
        return pai_messages.ModelResponse(
            parts=[pai_messages.TextPart("SITUATION: done.")]
        )

    outcome = await _agent(mailbox, script).gather(_request())

    rejected = [s for s in outcome.steps if s.note.startswith("rejected")]
    assert len(rejected) == 1
    assert "No tool returned m-invented" in rejected[0].result["error"]
    first, second = [
        step for step in _tool_steps(outcome, "keep") if not step.note
    ]
    # Seen only as a snippet: its text comes back, and nothing is kept.
    assert first.result["kept"] == []
    assert first.result["messages"][0]["text"].startswith("The capacity")
    assert "Not kept yet" in first.result["note"]
    # Read now: the same call keeps it.
    assert len(second.result["kept"]) == 1
    assert "messages" not in second.result
    assert any(
        line.startswith("requests: matters high, 80% covered")
        for line in second.result["needs"]
    )
    assert outcome.stop_reason is briefs.StopReason.FINISHED
    stopped = outcome.events[-1]
    assert stopped.kind is traces.EventKind.GATHERING_STOPPED
    offers = json.loads(stopped.detail)["offers"]
    assert [o["kept_need"] for o in offers if o["kept_need"]] == ["requests"]
    assert [o["opened"] for o in offers if o["kept_need"]] == [True]


async def test_the_writer_is_asked_in_the_baselines_words(mailbox):
    seen: list[str] = []

    def stop_at_once(
        messages: list[pai_messages.ModelMessage],
        info: function_model.AgentInfo,
    ) -> pai_messages.ModelResponse:
        return pai_messages.ModelResponse(
            parts=[pai_messages.TextPart("EVIDENCE: none")]
        )

    def record(
        messages: list[pai_messages.ModelMessage],
        info: function_model.AgentInfo,
    ) -> pai_messages.ModelResponse:
        last = messages[-1].parts[-1]
        assert isinstance(last, pai_messages.UserPromptPart)
        seen.append(str(last.content))
        return pai_messages.ModelResponse(
            parts=[
                pai_messages.TextPart(
                    json.dumps(
                        {
                            "situation": "x",
                            "evidence": [],
                            "conflicts": [],
                            "gaps": [],
                            "uncertain": [],
                        }
                    )
                )
            ]
        )

    read_model, _, name = utility_adapters.build_models("test", "")
    agent = guided.GuidedGatherer(
        mailbox,
        read_model=read_model,
        gather_model=function_model.FunctionModel(stop_at_once),
        write_model=function_model.FunctionModel(record),
        model_name=name,
        owner=OWNER,
        context_tokens=8192,
    )

    outcome = await agent.gather(_request())

    assert seen == [agents.write_instruction(briefs.StopReason.FINISHED)]
    assert outcome.brief.situation == "x"
    assert not _tool_steps(outcome, "search_mail")


def _looks(*ids: str) -> guided.FirstLook:
    async def first_look(
        request: gathering_service.RunRequest,
    ) -> list[tuple[str, float]]:
        return [(message_id, 0.8) for message_id in ids]

    return first_look


def test_a_message_tied_to_the_trigger_is_not_estimated_as_unrelated():
    # Found by its tie to the trigger, a message matches no query. Its
    # estimate must use the tie, or every such message is worth less than
    # its reading cost whatever it says.
    unmatched = _hit("m-tied").model_copy(update={"share": {}})
    alone = ledgers.Ledger(_states(state=needs.Level.HIGH), CONFIG, NUMBERS)
    tied = ledgers.Ledger(_states(state=needs.Level.HIGH), CONFIG, NUMBERS)

    assert alone.offer(unmatched, ledgers.TRIGGER).score < 0
    assert tied.offer(unmatched, ledgers.TRIGGER, link=0.8).score > 0
    # The advice reads the same estimate.
    best = tied.best_unread()
    assert best is not None
    assert best.score > 0


async def test_a_first_look_that_lists_nothing_is_not_a_lookup(mailbox):
    def stop_at_once(
        messages: list[pai_messages.ModelMessage],
        info: function_model.AgentInfo,
    ) -> pai_messages.ModelResponse:
        return pai_messages.ModelResponse(
            parts=[pai_messages.TextPart("Nothing is needed.")]
        )

    agent = _agent(mailbox, stop_at_once, first_look=_looks())

    outcome = await agent.gather(_request())

    assert not [s for s in outcome.steps if s.kind is traces.StepKind.TOOL]


async def test_the_first_look_is_shown_before_any_search_and_can_be_cited(
    mailbox,
):
    prompts: list[str] = []

    def stop_at_once(
        messages: list[pai_messages.ModelMessage],
        info: function_model.AgentInfo,
    ) -> pai_messages.ModelResponse:
        prompts.append(
            "".join(
                str(part.content)
                for part in messages[0].parts
                if isinstance(part, pai_messages.UserPromptPart)
            )
        )
        return pai_messages.ModelResponse(
            parts=[pai_messages.TextPart("Nothing more is needed.")]
        )

    ids = [f"m-{number:02d}" for number in range(7)]
    agent = _agent(mailbox, stop_at_once, first_look=_looks(*ids))

    outcome = await agent.gather(_request())

    # Only the best five are listed, and each can be cited in the brief.
    assert outcome.returned_ids == ids[:5]
    assert all(message_id in prompts[0] for message_id in ids[:5])
    assert ids[5] not in prompts[0]
    assert [
        s.name for s in outcome.steps if s.kind is traces.StepKind.TOOL
    ] == ["first_look"]


async def test_a_first_look_that_reaches_past_the_trigger_fails_loudly(
    mailbox,
):
    agent = _agent(mailbox, _always_search, first_look=_looks("m-late"))

    with pytest.raises(ValueError, match="not sent before the trigger"):
        await agent.gather(_request())


async def test_a_first_look_in_search_joins_the_models_own_results(mailbox):
    prompts: list[str] = []

    def search_once(
        messages: list[pai_messages.ModelMessage],
        info: function_model.AgentInfo,
    ) -> pai_messages.ModelResponse:
        if len(messages) == 1:
            prompts.append(
                "".join(
                    str(part.content)
                    for part in messages[0].parts
                    if isinstance(part, pai_messages.UserPromptPart)
                )
            )
            return _call("search_mail", query="nothing matches this", limit=5)
        return pai_messages.ModelResponse(
            parts=[pai_messages.TextPart("Nothing more is needed.")]
        )

    ids = [f"m-{number:02d}" for number in range(7)]
    agent = _agent(
        mailbox,
        search_once,
        first_look=_looks(*ids),
        first_look_in=guided.SEARCH,
    )

    outcome = await agent.gather(_request())

    # Nothing is listed up front, and no lookup is made before the model's.
    assert not any(message_id in prompts[0] for message_id in ids)
    assert not _tool_steps(outcome, "first_look")
    # Its search matched nothing, and still got the three best tied mails.
    [search] = _tool_steps(outcome, "search_mail")
    assert [row["id"] for row in search.result["results"]] == ids[:3]
    assert {row["added_by"] for row in search.result["results"]} == {"trigger"}
