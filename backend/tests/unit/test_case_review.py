import pytest

from utility_driven_rag_agent.gathering.application import case_review
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import review_sheets
from utility_driven_rag_agent.gathering.domain import splits


def _mail(number: int, thread: str) -> mail.Message:
    return mail.Message(
        id=f"m-{number}",
        thread_id=thread,
        sent_at=f"2002-05-{number % 28 + 1:02d}T10:00:00Z",
        sender="a@example.com",
        to=("b@example.com",),
        cc=(),
        subject="s",
        body="b",
        quoted="",
    )


class Store:
    def __init__(self) -> None:
        self._mails = {
            one.id: one
            for one in (
                _mail(1, "t-a"),
                _mail(2, "t-b"),
                _mail(3, "t-a"),
                _mail(4, "t-c"),
                _mail(5, "t-d"),
                _mail(6, "t-e"),
                _mail(7, "t-f"),
                _mail(20, "t-twenty"),
                _mail(21, "t-twenty-one"),
                _mail(22, "t-twenty"),
                _mail(30, "t-thirty"),
                _mail(31, "t-thirty-one"),
                _mail(32, "t-thirty-two"),
            )
        }

    def find(self, message_id: str) -> mail.Message | None:
        return self._mails.get(message_id)


def _case(
    case_id: str, trigger: str, *needed: str, superseded: tuple[str, ...] = ()
) -> grading.Case:
    return grading.Case(
        case_id=case_id,
        behaviour="A",
        trigger_id=trigger,
        as_of="2002-06-01T00:00:00Z",
        goal="g",
        critical_ids=list(needed[:1]),
        critical_groups=[list(needed)] if needed else [],
        superseded_ids=list(superseded),
        noise_ids=["m-99"],
        expect_gap=False,
        expect_conflict=False,
        expect_no_gathering=False,
        quotes={},
        verified_by="model",
        notes="",
    )


SEEN = [_case("A1", "m-1", "m-20"), _case("C1", "m-2", superseded=("m-21",))]
NEW = [
    # Its trigger is in the thread of A1's trigger.
    _case("N1", "m-3"),
    # Shares C1's replaced mail.
    _case("N2", "m-4", "m-21"),
    # Two that touch nothing seen.
    _case("N3", "m-5", "m-30"),
    _case("N4", "m-6", "m-31"),
    # Not accepted by the reviewer.
    _case("N5", "m-6", "m-32"),
]
YES = review_sheets.Mark(status=review_sheets.ACCEPTED)
MARKS = {
    "N1": YES,
    "N2": YES,
    "N3": YES,
    "N4": YES,
    "N5": review_sheets.Mark(status=review_sheets.REJECTED, reason="weak"),
}


def test_members_carry_the_triggers_thread_and_the_decisive_mail():
    found = case_review.members(SEEN, Store(), seen=True)

    assert found == [
        splits.Member(
            case_id="A1",
            trigger_id="m-1",
            thread_ids=("t-a", "t-twenty"),
            decisive_ids=("m-20",),
            seen=True,
        ),
        splits.Member(
            case_id="C1",
            trigger_id="m-2",
            thread_ids=("t-b", "t-twenty-one"),
            decisive_ids=("m-21",),
            seen=True,
        ),
    ]


def test_noise_mail_is_not_what_relates_two_cases():
    # Every fixture case names m-99 as noise. They stay apart.
    division = case_review.divide(SEEN, NEW, Store(), marks=MARKS)

    assert ("N3",) in division.split.groups
    assert ("N4",) in division.split.groups


def test_accepted_new_cases_join_development_or_are_held_out():
    division = case_review.divide(SEEN, NEW, Store(), marks=MARKS)

    assert [case.case_id for case in division.joined] == ["N1", "N2"]
    assert [case.case_id for case in division.held_out] == ["N3", "N4"]
    assert division.split.development == ("A1", "C1", "N1", "N2")
    assert division.split.held_out == ("N3", "N4")
    assert division.left_out == 1


def test_a_case_nobody_accepted_is_in_neither_split():
    division = case_review.divide(SEEN, NEW, Store(), marks={"N3": YES})

    assert division.split.held_out == ("N3",)
    assert division.joined == ()
    assert division.left_out == 4
    # The seen cases need no mark: they were looked at already.
    assert division.split.development == ("A1", "C1")


def test_a_variant_of_a_seen_case_joins_development():
    division = case_review.divide(
        SEEN, NEW, Store(), marks=MARKS, variant_of={"N4": "A1"}
    )

    assert [case.case_id for case in division.joined] == ["N1", "N2", "N4"]
    assert [case.case_id for case in division.held_out] == ["N3"]


def test_a_new_case_with_a_seen_id_is_refused():
    with pytest.raises(ValueError, match="id of a seen case"):
        case_review.divide(
            SEEN, [_case("A1", "m-5")], Store(), marks={"A1": YES}
        )


def test_needed_mail_in_the_thread_of_seen_needed_mail_joins_development():
    # m-22 is another mail of the thread of A1's needed mail m-20.
    new = [_case("N6", "m-7", "m-22")]

    division = case_review.divide(SEEN, new, Store(), marks={"N6": YES})

    assert [case.case_id for case in division.joined] == ["N6"]
    assert division.held_out == ()


def test_mail_that_is_not_in_the_mailbox_is_an_error():
    with pytest.raises(case_review.UnknownMailError, match="m-404"):
        case_review.members([_case("X", "m-404")], Store(), seen=False)
    with pytest.raises(case_review.UnknownMailError, match="m-405"):
        case_review.members([_case("X", "m-1", "m-405")], Store(), seen=False)


def _written(**changes: object) -> grading.Case:
    fields: dict[str, object] = {
        "case_id": "W1",
        "behaviour": "C",
        "trigger_id": "m-6",
        "as_of": "2002-05-07T10:00:00Z",
        "goal": "g",
        "critical_ids": ["m-4"],
        "critical_groups": [["m-4", "m-3"]],
        "superseded_ids": ["m-2"],
        "noise_ids": ["m-1"],
        "expect_gap": False,
        "expect_conflict": False,
        "expect_no_gathering": False,
        "quotes": {"m-6": "b", "m-4": "b", "m-3": "b", "m-2": "s", "m-1": "b"},
        "verified_by": "model",
        "notes": "",
    }
    return grading.Case.model_validate(fields | changes)


def test_a_well_formed_case_has_no_problems():
    assert case_review.case_problems(_written(), Store()) == []


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"trigger_id": "m-404"}, "the trigger m-404 is not in the mailbox"),
        (
            {"as_of": "2002-05-07T10:00:01Z"},
            "as_of is not the time the trigger was sent",
        ),
        ({"noise_ids": ["m-404"]}, "m-404 is not in the mailbox"),
        # m-7 is sent after the trigger m-6.
        ({"superseded_ids": ["m-7"]}, "m-7 was not sent before the trigger"),
        ({"quotes": {"m-6": "b", "m-4": "b"}}, "m-3 has no quote"),
        (
            {
                "quotes": {
                    "m-6": "b",
                    "m-4": "x",
                    "m-3": "b",
                    "m-2": "s",
                    "m-1": "b",
                }
            },
            "the quote of m-4 is not in that mail",
        ),
        ({"critical_groups": [["m-4"], []]}, "a group of needed mail is empty"),
        (
            {"critical_ids": []},
            "critical_ids and critical_groups do not go together",
        ),
        (
            {"critical_groups": [["m-4"], ["m-4", "m-3"]]},
            "m-4 does not lead exactly one group",
        ),
        (
            {"expect_no_gathering": True},
            "a case that needs no lookup names mail or a gap",
        ),
        (
            {"expect_gap": True},
            "a case that expects a gap names needed mail",
        ),
    ],
)
def test_each_broken_rule_is_named(changes: dict[str, object], problem: str):
    assert problem in case_review.case_problems(_written(**changes), Store())


def test_a_problem_names_ids_and_never_the_text_of_a_mail():
    store = Store()
    wrong = _written(
        quotes={"m-6": "b", "m-4": "SECRET WORDS", "m-3": "b", "m-2": "s"}
    )

    lines = case_review.case_problems(wrong, store)

    assert lines
    assert not any("SECRET" in line for line in lines)
