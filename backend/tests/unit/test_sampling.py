import collections

import pytest

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import sampling


def _mail(number: int, length: int, thread: str) -> mail.Message:
    return mail.Message(
        id=f"m-{number:04d}",
        thread_id=thread,
        sent_at=f"2002-01-01T00:{number // 60:02d}:{number % 60:02d}Z",
        sender="a@example.com",
        to=("b@example.com",),
        cc=(),
        subject="s",
        body="x" * length,
        quoted="",
    )


def _mailbox() -> list[mail.Message]:
    found: list[mail.Message] = []
    # 300 short mails alone in their thread, 80 medium in threads of four,
    # 20 long in one thread of twenty.
    found += [_mail(n, 100, f"t-solo-{n}") for n in range(300)]
    found += [_mail(300 + n, 800, f"t-four-{n // 4}") for n in range(80)]
    found += [_mail(380 + n, 5000, "t-big") for n in range(20)]
    return found


def test_the_sample_follows_the_sizes_of_the_groups():
    picked = sampling.representative(_mailbox(), 40, seed=1)

    lengths = collections.Counter(len(message.body) for message in picked)
    assert len(picked) == 40
    assert lengths == {100: 30, 800: 8, 5000: 2}


def test_every_group_with_mail_gets_a_place():
    rare = [*_mailbox(), _mail(999, 2000, "t-rare")]

    picked = sampling.representative(rare, 10, seed=1)

    assert "m-0999" in {message.id for message in picked}
    assert len(picked) == 10


def test_the_same_seed_gives_the_same_mails_and_another_seed_others():
    first = sampling.representative(_mailbox(), 40, seed=1)
    again = sampling.representative(list(reversed(_mailbox())), 40, seed=1)
    other = sampling.representative(_mailbox(), 40, seed=2)

    assert [message.id for message in first] == [m.id for m in again]
    assert [message.id for message in first] != [m.id for m in other]


def test_the_sample_is_oldest_first_and_holds_no_mail_twice():
    picked = sampling.representative(_mailbox(), 40, seed=1)

    assert [m.sent_at for m in picked] == sorted(m.sent_at for m in picked)
    assert len({message.id for message in picked}) == 40


def test_asking_for_too_many_or_too_few_is_an_error():
    with pytest.raises(ValueError, match="Cannot pick"):
        sampling.representative(_mailbox(), 401, seed=1)
    with pytest.raises(ValueError, match="Cannot pick"):
        sampling.representative(_mailbox(), 2, seed=1)
