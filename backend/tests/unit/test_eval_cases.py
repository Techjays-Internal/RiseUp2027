import collections
import json
import pathlib
from typing import Any

import pytest

from utility_driven_rag_agent.gathering.domain import grading

_REPO = pathlib.Path(__file__).parents[3]
_CASES = _REPO / "evals" / "cases.jsonl"
_MESSAGES = _REPO / "data" / "mailbox" / "messages.jsonl"


@pytest.fixture(scope="module")
def by_id() -> dict[str, dict[str, Any]]:
    lines = _MESSAGES.read_text("utf-8").splitlines()
    return {message["id"]: message for message in map(json.loads, lines)}


@pytest.fixture(scope="module")
def cases() -> list[grading.Case]:
    # `Case` forbids unknown fields, so this also checks the field names.
    lines = _CASES.read_text("utf-8").splitlines()
    return [grading.Case.model_validate_json(line) for line in lines]


def _cited(case: grading.Case) -> set[str]:
    grouped = {i for group in case.critical_groups for i in group}
    return grouped | {
        *case.critical_ids,
        *case.superseded_ids,
        *case.noise_ids,
    }


def _squash(text: str) -> str:
    return " ".join(text.split())


def test_case_ids_are_unique(cases: list[grading.Case]):
    counts = collections.Counter(case.case_id for case in cases)

    assert [case_id for case_id, count in counts.items() if count > 1] == []


def test_every_id_in_the_golden_set_is_a_real_message(
    cases: list[grading.Case], by_id: dict[str, dict[str, Any]]
):
    named = {
        message_id
        for case in cases
        for message_id in (case.trigger_id, *case.quotes, *_cited(case))
    }

    assert named - set(by_id) == set()


def test_as_of_is_the_time_the_trigger_was_sent(
    cases: list[grading.Case], by_id: dict[str, dict[str, Any]]
):
    for case in cases:
        assert case.as_of == by_id[case.trigger_id]["sent_at"], case.case_id


def test_no_case_cites_mail_from_the_future(
    cases: list[grading.Case], by_id: dict[str, dict[str, Any]]
):
    late = [
        (case.case_id, message_id)
        for case in cases
        for message_id in sorted(_cited(case))
        if by_id[message_id]["sent_at"] >= case.as_of
    ]

    assert late == []


def test_every_critical_id_leads_exactly_one_group(
    cases: list[grading.Case],
):
    for case in cases:
        groups = case.critical_groups
        assert all(groups), case.case_id
        for message_id in case.critical_ids:
            holding = [group for group in groups if message_id in group]
            assert len(holding) == 1, (case.case_id, message_id)
        assert bool(groups) == bool(case.critical_ids), case.case_id


def test_a_case_expects_one_thing(cases: list[grading.Case]):
    for case in cases:
        if case.expect_no_gathering:
            assert not _cited(case), case.case_id
            assert not case.expect_gap, case.case_id
        if case.expect_gap:
            assert not case.critical_groups, case.case_id


def test_every_cited_message_has_a_quote(cases: list[grading.Case]):
    for case in cases:
        assert _cited(case) | {case.trigger_id} <= set(case.quotes), (
            case.case_id
        )


def test_every_quote_is_word_for_word_in_its_message(
    cases: list[grading.Case], by_id: dict[str, dict[str, Any]]
):
    wrong = [
        (case.case_id, message_id)
        for case in cases
        for message_id, quote in case.quotes.items()
        if _squash(quote)
        not in _squash(
            " ".join(
                by_id[message_id][field]
                for field in ("subject", "body", "quoted")
            )
        )
    ]

    assert wrong == []
