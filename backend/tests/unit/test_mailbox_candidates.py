"""The lookups the utility agent makes, on a small mailbox file."""

import json
import pathlib
from typing import Any

import pytest

from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox

OWNER = "owner@example.com"
AS_OF = "2002-06-01T00:00:00Z"
STATE = needs.NeedKind.STATE
COMMITMENTS = needs.NeedKind.COMMITMENTS


def _raw(
    message_id: str,
    sent_at: str,
    body: str,
    *,
    thread_id: str = "t-rates",
    quoted: str = "",
) -> dict[str, Any]:
    return {
        "id": message_id,
        "thread_id": thread_id,
        "sent_at": sent_at,
        "from": OWNER,
        "to": ["client@example.com"],
        "cc": [],
        "subject": "Renewal terms",
        "body": body,
        "quoted": quoted,
        "folders": ["sent"],
        "source_path": "x",
    }


@pytest.fixture
def mailbox(tmp_path: pathlib.Path) -> jsonl_mailbox.JsonlMailbox:
    messages = [
        _raw("m-1", "2002-01-05T10:00:00Z", "We will hold 35,465 Dth."),
        _raw("m-2", "2002-02-01T10:00:00Z", "Volume is 35465 per KeySpan."),
        _raw("m-3", "2002-03-01T10:00:00Z", "Lunch?", thread_id="t-lunch"),
        _raw(
            "m-4",
            "2002-04-01T10:00:00Z",
            "Agreed.",
            quoted="We will hold 35,465 Dth.",
        ),
        _raw("m-trigger", AS_OF, "Release 35,465 Dth to KeySpan on July 1."),
        _raw("m-late", "2002-07-01T10:00:00Z", "35465 again, later."),
    ]
    path = tmp_path / "messages.jsonl"
    path.write_text("\n".join(json.dumps(m) for m in messages) + "\n")
    return jsonl_mailbox.JsonlMailbox(path)


def _context(
    need_queries: dict[needs.NeedKind, list[str]] | None = None,
    *,
    figure_max_messages: int = 30,
) -> candidates.LookupContext:
    return candidates.LookupContext(
        as_of=AS_OF,
        owner=OWNER,
        trigger_id="m-trigger",
        trigger_text="Renewal terms Release 35,465 Dth to KeySpan on July 1.",
        goal=None,
        people=["client@example.com"],
        need_queries=need_queries or {},
        figure_max_messages=figure_max_messages,
    )


def _ids(found: candidates.Found) -> list[str]:
    return [hit.id for hit in found.hits]


def test_a_text_lookup_returns_only_mail_before_as_of(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    ask = candidates.LookupRequest(
        route=candidates.Route.TRIGGER, query="KeySpan volume", limit=50
    )

    found = mailbox.find_candidates(ask, _context())

    assert _ids(found) == ["m-2"]
    assert found.latency_seconds >= 0


def test_a_thread_lookup_gives_the_newest_messages_of_the_thread(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    ask = candidates.LookupRequest(
        route=candidates.Route.THREAD, thread_id="t-rates", limit=2
    )

    found = mailbox.find_candidates(ask, _context())

    assert _ids(found) == ["m-2", "m-4"]


def test_a_figures_lookup_finds_every_spelling_of_the_figure(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    ask = candidates.LookupRequest(
        route=candidates.Route.FIGURES,
        figures=["35465"],
        source_id="m-trigger",
        limit=20,
    )

    found = mailbox.find_candidates(ask, _context())

    assert _ids(found) == ["m-1", "m-2", "m-4"]


def test_a_figure_shared_by_too_many_messages_links_nothing(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    ask = candidates.LookupRequest(
        route=candidates.Route.FIGURES, figures=["35465"], limit=20
    )

    found = mailbox.find_candidates(ask, _context(figure_max_messages=2))

    assert _ids(found) == []


def test_a_figures_lookup_leaves_out_the_message_it_follows(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    ask = candidates.LookupRequest(
        route=candidates.Route.FIGURES,
        figures=["35465"],
        source_id="m-2",
        limit=20,
    )

    found = mailbox.find_candidates(ask, _context())

    assert _ids(found) == ["m-1", "m-4"]


def test_a_hit_says_how_much_of_each_needs_query_it_matches(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    ask = candidates.LookupRequest(
        route=candidates.Route.THREAD, thread_id="t-rates", limit=20
    )
    queries = {STATE: ["KeySpan volume"], COMMITMENTS: ["KeySpan zebra"]}

    found = mailbox.find_candidates(ask, _context(queries))

    by_id = {hit.id: hit for hit in found.hits}
    assert by_id["m-2"].share[STATE] == pytest.approx(1.0)
    assert 0 < by_id["m-2"].share[COMMITMENTS] < 1
    assert by_id["m-1"].share[STATE] == 0.0


def test_a_need_with_no_query_is_matched_by_the_triggers_words(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    ask = candidates.LookupRequest(
        route=candidates.Route.THREAD, thread_id="t-rates", limit=20
    )

    found = mailbox.find_candidates(ask, _context())

    by_id = {hit.id: hit for hit in found.hits}
    assert by_id["m-2"].share[needs.NeedKind.TONE] > 0
    assert by_id["m-2"].share[STATE] == by_id["m-2"].share[COMMITMENTS]


def test_hits_carry_cues_and_figures_from_the_full_text(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    ask = candidates.LookupRequest(
        route=candidates.Route.THREAD, thread_id="t-rates", limit=20
    )

    found = mailbox.find_candidates(ask, _context())

    by_id = {hit.id: hit for hit in found.hits}
    assert by_id["m-1"].cue[COMMITMENTS] is candidates.Cue.NEW
    assert by_id["m-4"].cue[COMMITMENTS] is candidates.Cue.NEW
    assert by_id["m-1"].figures == ["35465"]
    assert by_id["m-1"].owner_involved and by_id["m-1"].shares_person


def test_the_original_is_a_duplicate_once_the_reply_quoting_it_is_taken(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    assert mailbox.duplicates(["m-4"], ["m-1", "m-2", "m-3"]) == ["m-1"]
    assert mailbox.duplicates([], ["m-1"]) == []


def test_text_scores_cover_every_message_before_as_of(
    mailbox: jsonl_mailbox.JsonlMailbox,
):
    scores = mailbox.text_scores("KeySpan volume", AS_OF)

    assert set(scores) == {"m-1", "m-2", "m-3", "m-4"}
    assert scores["m-2"] > 0 and scores["m-3"] == 0
    assert mailbox.ids_before(AS_OF) == ["m-1", "m-2", "m-3", "m-4"]
