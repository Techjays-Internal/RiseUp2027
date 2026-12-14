import pytest

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import subsets

PATTERNS = subsets.A1_E1_HISTORY


def _mail(
    name: str,
    thread: str,
    body: str = "Lunch on Friday?",
    *,
    subject: str = "note",
    quoted: str = "",
) -> mail.Message:
    return mail.Message(
        id=f"m-{name}",
        thread_id=f"t-{thread}",
        sent_at=f"2002-01-{int(name[-2:]):02d}T08:00:00Z",
        sender="a@example.com",
        to=("b@example.com",),
        cc=(),
        subject=subject,
        body=body,
        quoted=quoted,
    )


def _mailbox() -> list[mail.Message]:
    filler = [
        _mail(f"x{number:02d}", f"x{number}", "word " * (number * 40))
        for number in range(1, 29)
    ]
    return [
        _mail("c01", "deal"),
        _mail("c02", "deal"),
        _mail("c03", "deal"),
        _mail("h04", "other", "The term on contract 125008 is 35,465."),
        _mail("h05", "more", "see 1250-08", subject="Re: capacity"),
        _mail("h06", "more2", "ok", quoted="> BOSTON GAS wants it back"),
        _mail("h07", "more3", "KeySpan called."),
        _mail("n08", "near", "contract 1250080 and 91250-08 are others"),
        _mail("k09", "done"),
        *filler,
    ]


def _pick(
    messages: list[mail.Message], *, limit: int = 12, seed: int = 1
) -> subsets.Subset:
    return subsets.development(
        messages,
        case_ids=["m-c01"],
        compiled_ids=["m-k09", "m-c02"],
        history_patterns=PATTERNS,
        limit=limit,
        seed=seed,
    )


def _reasons(subset: subsets.Subset) -> dict[str, tuple[str, ...]]:
    return {member.message_id: member.reasons for member in subset.members}


def test_each_rule_takes_its_mail_and_every_reason_is_kept():
    found = _reasons(_pick(_mailbox()))

    assert found["m-c01"] == ("case",)
    assert found["m-c02"] == ("thread", "compiled")
    assert found["m-c03"] == ("thread",)
    assert found["m-h04"] == ("history",)
    assert found["m-h05"] == ("history",)
    assert found["m-h06"] == ("history",)
    assert found["m-h07"] == ("history",)
    assert found["m-k09"] == ("compiled",)
    # A longer number that only contains the contract number is another.
    assert "m-n08" not in found or found["m-n08"] == ("spread",)


def test_the_rest_is_filled_up_to_the_limit_and_no_further():
    subset = _pick(_mailbox(), limit=20)

    assert len(subset.members) == 20
    assert subset.ids == tuple(sorted(subset.ids))
    assert len(set(subset.ids)) == 20
    assert subset.taken_by() == {
        "case": 1,
        "thread": 2,
        "history": 4,
        "compiled": 1,
        "spread": 12,
    }
    assert subset.wanted_by()["compiled"] == 2


def test_the_same_arguments_give_the_same_mails_in_any_mailbox_order():
    messages = _mailbox()

    first = _pick(messages, limit=20)
    again = _pick(list(reversed(messages)), limit=20)
    other_seed = _pick(messages, limit=20, seed=2)

    assert first == again
    assert other_seed.ids != first.ids
    # Only the filling depends on the seed.
    fixed = {
        member.message_id
        for member in first.members
        if member.reasons[0] != "spread"
    }
    assert fixed <= set(other_seed.ids)


def test_the_rules_are_never_cut_to_fit():
    with pytest.raises(ValueError, match="want 8 mails, the limit is 7"):
        _pick(_mailbox(), limit=7)

    exact = _pick(_mailbox(), limit=8)

    assert len(exact.members) == 8
    assert exact.taken_by()["spread"] == 0


def test_a_named_mail_that_does_not_exist_is_an_error():
    with pytest.raises(ValueError, match="m-gone"):
        subsets.development(
            _mailbox(),
            case_ids=["m-gone"],
            compiled_ids=[],
            history_patterns=PATTERNS,
            limit=20,
            seed=1,
        )


def test_a_small_mailbox_is_taken_whole():
    messages = _mailbox()[:9]

    subset = _pick(messages, limit=500)

    assert len(subset.members) == 9


def test_the_fingerprint_of_ids_ignores_their_order():
    assert subsets.ids_digest(["m-b", "m-a"]) == subsets.ids_digest(
        ["m-a", "m-b"]
    )
    assert subsets.ids_digest(["m-a"]) != subsets.ids_digest(["m-a", "m-b"])
