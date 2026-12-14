import hashlib
import json
import pathlib
from typing import Any

import pytest

from utility_driven_rag_agent.gathering.domain import packing

_MAILBOX = pathlib.Path(__file__).parents[3] / "data" / "mailbox"
# A submission refuses files over 95 MB. The slice is meant to stay small.
_MAX_BYTES = 20 * 1024 * 1024
_MESSAGE_FIELDS = {
    "id",
    "thread_id",
    "sent_at",
    "from",
    "to",
    "cc",
    "subject",
    "body",
    "quoted",
    "folders",
    "source_path",
}
_CASE_FIELDS = {
    "case_id",
    "behaviour",
    "trigger_id",
    "as_of",
    "goal",
    "critical_ids",
    "superseded_ids",
    "noise_ids",
    "expect_gap",
    "expect_no_gathering",
    "quotes",
    "verified_by",
    "notes",
}
_CITED = ("critical_ids", "superseded_ids", "noise_ids")


def _load_messages() -> list[dict[str, Any]]:
    lines = (_MAILBOX / "messages.jsonl").read_text("utf-8").splitlines()
    return [json.loads(line) for line in lines]


@pytest.fixture(scope="module")
def messages() -> list[dict[str, Any]]:
    return _load_messages()


@pytest.fixture(scope="module")
def by_id(messages: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {message["id"]: message for message in messages}


@pytest.fixture(scope="module")
def cases() -> list[dict[str, Any]]:
    key = json.loads((_MAILBOX / "answer_key.json").read_text("utf-8"))
    return key["cases"]


def _squash(text: str) -> str:
    return " ".join(text.split())


def test_the_slice_is_small_enough_to_travel_with_the_repo():
    assert (_MAILBOX / "messages.jsonl").stat().st_size < _MAX_BYTES


def test_the_answer_key_was_written_for_this_exact_slice():
    # A rebuilt slice with other contents needs its cases checked again.
    key = json.loads((_MAILBOX / "answer_key.json").read_text("utf-8"))
    slice_bytes = (_MAILBOX / "messages.jsonl").read_bytes()

    assert key["slice_sha256"] == hashlib.sha256(slice_bytes).hexdigest()


def test_message_ids_are_unique(messages: list[dict[str, Any]]):
    ids = [message["id"] for message in messages]

    assert len(set(ids)) == len(ids)


def test_every_message_has_exactly_the_contract_fields(
    messages: list[dict[str, Any]],
):
    assert all(set(message) == _MESSAGE_FIELDS for message in messages)


def test_messages_are_sorted_by_time(messages: list[dict[str, Any]]):
    order = [(message["sent_at"], message["id"]) for message in messages]

    assert order == sorted(order)


def test_every_case_has_exactly_the_agreed_fields(
    cases: list[dict[str, Any]],
):
    assert cases
    assert all(set(case) == _CASE_FIELDS for case in cases)


def test_every_id_in_the_answer_key_is_a_real_message(
    cases: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]
):
    named = {
        message_id
        for case in cases
        for message_id in (
            case["trigger_id"],
            *case["quotes"],
            *(i for field in _CITED for i in case[field]),
        )
    }

    assert named - set(by_id) == set()


def test_as_of_is_the_time_the_trigger_was_sent(
    cases: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]
):
    for case in cases:
        assert case["as_of"] == by_id[case["trigger_id"]]["sent_at"]


def test_no_case_cites_mail_from_the_future(
    cases: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]
):
    late = [
        (case["case_id"], message_id)
        for case in cases
        for field in _CITED
        for message_id in case[field]
        if by_id[message_id]["sent_at"] >= case["as_of"]
    ]

    assert late == []


def test_every_cited_message_has_a_quote(cases: list[dict[str, Any]]):
    for case in cases:
        cited = {i for field in _CITED for i in case[field]}

        assert cited <= set(case["quotes"])


def test_every_quote_is_word_for_word_in_its_message(
    cases: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]
):
    wrong = [
        (case["case_id"], message_id)
        for case in cases
        for message_id, quote in case["quotes"].items()
        if _squash(quote)
        not in _squash(
            " ".join(
                by_id[message_id][field]
                for field in ("subject", "body", "quoted")
            )
        )
    ]

    assert wrong == []


def test_no_mail_of_the_slice_holds_a_line_the_pipeline_writes(
    messages: list[dict[str, Any]],
):
    # The packer marks a mail line that looks like one of the
    # pipeline's own headings (`packing.as_content`). Real mail has no
    # such line: a heading added there that real mail does hold would
    # change what every arm is shown, and fails here first.
    marked = [
        one["id"]
        for one in messages
        if any(
            packing.imitates_layout(one[field] or "")
            for field in ("body", "quoted")
        )
    ]

    assert marked == []
