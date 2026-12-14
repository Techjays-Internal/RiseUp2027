from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import review_sheets
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.runtime import settings


def _mail(number: int, body: str, quoted: str = "") -> mail.Message:
    return mail.Message(
        id=f"m-{number}",
        thread_id=f"t-{number}",
        sent_at=f"2002-05-{number:02d}T10:00:00Z",
        sender="a@example.com",
        to=("b@example.com",),
        cc=(),
        subject=f"subject {number}",
        body=body,
        quoted=quoted,
    )


MAILS = {
    one.id: one
    for one in (
        _mail(9, "Can we release the capacity?"),
        _mail(1, "The volume agreed is 35,465 Dth/d."),
        _mail(2, "", quoted="> The volume agreed is 35,465 Dth/d."),
        _mail(3, "Yes, pay it."),
        _mail(4, "Lunch on Friday?"),
        _mail(5, "x" * 3000),
    )
}


def _case(case_id: str, **changes: object) -> grading.Case:
    fields: dict[str, object] = {
        "case_id": case_id,
        "behaviour": "A",
        "trigger_id": "m-9",
        "as_of": "2002-05-09T10:00:00Z",
        "goal": "What must be known first?",
        "critical_ids": ["m-1"],
        "critical_groups": [["m-1", "m-2"]],
        "superseded_ids": ["m-3"],
        "noise_ids": ["m-4"],
        "expect_gap": False,
        "expect_conflict": True,
        "expect_no_gathering": False,
        "quotes": {"m-1": "The volume agreed is 35,465 Dth/d."},
        "verified_by": "model",
        "notes": "The earlier volume differs.",
    }
    return grading.Case.model_validate(fields | changes)


CASES = [_case("T1"), _case("T2", critical_groups=[["m-5"]], noise_ids=[])]
INTRO = ["Tick one box per case."]


def _sheet(marks: dict[str, review_sheets.Mark] | None = None) -> str:
    return review_sheets.render("Cases", INTRO, CASES, MAILS.get, marks or {})


def test_a_new_sheet_has_every_case_open():
    marks = review_sheets.read_marks(_sheet())

    assert marks == {
        "T1": review_sheets.Mark(),
        "T2": review_sheets.Mark(),
    }
    assert review_sheets.counts(marks, ["T1", "T2"]) == {
        "accepted": 0,
        "rejected": 0,
        "unclear": 0,
        "open": 2,
    }


def test_the_sheet_shows_a_case_in_full():
    sheet = _sheet()

    # The trigger, each named mail and the line that matters.
    for message_id in ("m-9", "m-1", "m-2", "m-3", "m-4"):
        assert f"`{message_id}`, 2002-05-" in sheet
    assert "Can we release the capacity?" in sheet
    assert (
        'The line that matters: "The volume agreed is 35,465 Dth/d."' in sheet
    )
    assert "What must be known first?" in sheet
    assert "Only mail sent before 2002-05-09T10:00:00Z counts." in sheet
    # A forward shows what it forwards, and says so.
    assert "this is the text it forwards" in sheet
    # A long message is cut, and the cut is marked.
    assert "[... cut here, the message goes on]" in sheet
    assert "x" * (review_sheets.SHEET_CHARS + 1) not in sheet


def test_the_sheet_says_what_the_grader_will_check():
    lines = review_sheets.expectations(CASES[0])

    assert lines == [
        "Cite one of `m-1`, `m-2` as evidence.",
        "Show `m-3` as superseded, never as current.",
        "Not cite `m-4` as evidence.",
        "Name a conflict between what the mails say.",
    ]
    assert review_sheets.expectations(
        _case(
            "T3",
            critical_groups=[],
            critical_ids=[],
            superseded_ids=[],
            noise_ids=[],
            expect_conflict=False,
            expect_gap=True,
        )
    ) == ["Name a gap: something it needed and could not find."]
    assert review_sheets.expectations(
        _case(
            "T4",
            critical_groups=[],
            critical_ids=[],
            superseded_ids=[],
            noise_ids=[],
            expect_conflict=False,
            expect_no_gathering=True,
        )
    ) == ["Look nothing up and give no evidence: none is needed."]


def test_ticked_boxes_are_read_back():
    sheet = (
        _sheet()
        .replace("- [ ] accept", "- [x] accept", 1)
        .replace(
            "- [ ] reject, because:",
            "- [X] reject, because: the mail is not needed",
        )
    )
    # The second replace ticked both cases' reject boxes.
    marks = review_sheets.read_marks(sheet)

    assert marks["T1"] == review_sheets.Mark(
        status=review_sheets.UNCLEAR, reason="the mail is not needed"
    )
    assert marks["T2"] == review_sheets.Mark(
        status=review_sheets.REJECTED, reason="the mail is not needed"
    )
    assert review_sheets.counts(marks, ["T1", "T2", "T9"]) == {
        "accepted": 0,
        "rejected": 1,
        "unclear": 1,
        "open": 1,
    }


def test_writing_the_sheet_again_keeps_the_ticked_boxes():
    marks = {
        "T1": review_sheets.Mark(status=review_sheets.ACCEPTED),
        "T2": review_sheets.Mark(
            status=review_sheets.REJECTED, reason="not needed"
        ),
    }

    again = review_sheets.read_marks(_sheet(marks))

    assert again == marks
    # And once more, from the sheet that was read.
    assert review_sheets.read_marks(_sheet(again)) == marks


def test_a_mail_that_is_not_in_the_mailbox_is_said_so():
    sheet = review_sheets.render(
        "Cases", INTRO, [_case("T5", noise_ids=["m-404"])], MAILS.get, {}
    )

    assert "`m-404` is NOT IN THE MAILBOX." in sheet


def test_the_17_development_cases_make_a_whole_sheet():
    config = settings.Settings(llm_model="test")
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    cases = agent_cli.load_cases(config)

    sheet = review_sheets.render("Cases", INTRO, cases, mailbox.find, {})

    assert "NOT IN THE MAILBOX" not in sheet
    assert sorted(review_sheets.read_marks(sheet)) == sorted(
        case.case_id for case in cases
    )
    assert all(review_sheets.expectations(case) for case in cases)
