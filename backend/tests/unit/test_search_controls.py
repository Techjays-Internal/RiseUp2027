from collections.abc import Sequence

import pytest

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import retrieval
from utility_driven_rag_agent.gathering.infrastructure import agents
from utility_driven_rag_agent.gathering.infrastructure import pipeline_adapters
from utility_driven_rag_agent.gathering.infrastructure import search_controls

_ELIGIBLE = retrieval.Eligibility(
    mailbox="m", access_scopes=("s",), cutoff=None
)


class Real:
    """Stands in for the real search: one hit on each path."""

    def __init__(self) -> None:
        self.fetched: list[Sequence[str]] = []

    def by_text(
        self, query: str, eligible: retrieval.Eligibility, limit: int
    ) -> list[retrieval.Hit]:
        return [retrieval.Hit(message_id="m-words", rank=1, score=1.0)]

    def by_vector(
        self,
        vector: Sequence[float],
        eligible: retrieval.Eligibility,
        limit: int,
    ) -> list[retrieval.Hit]:
        return [retrieval.Hit(message_id="m-meaning", rank=1, score=1.0)]

    def fetch(
        self, message_ids: Sequence[str], eligible: retrieval.Eligibility
    ) -> list[mail.Message]:
        self.fetched.append(message_ids)
        return []


def _found(control: search_controls.Control) -> tuple[list[str], list[str]]:
    weakened = search_controls.WeakenedSearch(Real(), control)
    words = weakened.by_text("a query", _ELIGIBLE, 10)
    meaning = weakened.by_vector([0.0], _ELIGIBLE, 10)
    return (
        [hit.message_id for hit in words],
        [hit.message_id for hit in meaning],
    )


@pytest.mark.parametrize(
    ("control", "words", "meaning"),
    [
        (search_controls.Control.KEYWORD_ONLY, ["m-words"], []),
        (search_controls.Control.VECTOR_ONLY, [], ["m-meaning"]),
        (search_controls.Control.NO_SEARCH, [], []),
    ],
)
def test_a_control_switches_off_its_paths_and_no_other(
    control: search_controls.Control, words: list[str], meaning: list[str]
):
    assert _found(control) == (words, meaning)


def test_a_weakened_search_fetches_as_the_real_one_does():
    real = Real()
    weakened = search_controls.WeakenedSearch(
        real, search_controls.Control.NO_SEARCH
    )

    weakened.fetch(["m-1"], _ELIGIBLE)

    assert real.fetched == [["m-1"]]


# --- The writer, without its instructions and with the note ------------

_TRIGGER = mail.Message(
    id="m-trigger",
    thread_id="t-1",
    sent_at="2001-05-01T10:00:00Z",
    sender="a@example.com",
    to=("owner@example.com",),
    cc=(),
    subject="Thanks",
    body="thanks",
    quoted="",
)


def _request() -> gathering_service.RunRequest:
    return gathering_service.RunRequest(
        trigger=_TRIGGER.id,
        trigger_message=_TRIGGER,
        goal="What must be known first?",
        as_of=_TRIGGER.sent_at,
        max_steps=6,
        time_limit_seconds=120.0,
    )


def _writer(**options: bool) -> pipeline_adapters.PydanticAIEvidenceWriter:
    return pipeline_adapters.PydanticAIEvidenceWriter(
        None, owner="owner@example.com", **options
    )


def test_a_bare_writer_is_shown_the_same_mail_without_its_instructions():
    told = agents.write_instruction(briefs.StopReason.FINISHED)
    system, prompt = _writer().compose(_request(), ["MAIL m-1\nA block."])

    bare_system, bare = search_controls.BareWriter(_writer()).compose(
        _request(), ["MAIL m-1\nA block."]
    )

    assert told in prompt
    assert told not in bare
    assert bare == prompt.removesuffix(told) + search_controls.BARE_INSTRUCTION
    assert "A block." in bare
    assert bare_system == search_controls.BARE_SYSTEM
    assert bare_system != system


def test_a_bare_writer_leaves_the_search_alone():
    assert not search_controls.Control.BARE_WRITER.weakens_search
    assert all(
        control.weakens_search
        for control in search_controls.Control
        if control is not search_controls.Control.BARE_WRITER
    )


def test_the_note_is_said_only_when_asked_and_nothing_is_shown():
    note = pipeline_adapters.NOTHING_SHOWN_NOTE
    asked = _writer(note_when_nothing_shown=True)

    assert note in asked.compose(_request(), [])[1]
    # Mail or memory is something to cite: no note.
    assert note not in asked.compose(_request(), ["MAIL m-1\nA block."])[1]
    assert note not in asked.compose(_request(), [], "MEMORY: a claim")[1]
    # The arms as they are compared never say it.
    assert note not in _writer().compose(_request(), [])[1]
    assert _writer().compose(_request(), ["b"]) == asked.compose(
        _request(), ["b"]
    )
