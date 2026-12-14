import itertools
import random

import pytest

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import case_review
from utility_driven_rag_agent.gathering.domain import splits
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.runtime import settings


def _case(
    case_id: str,
    trigger: str,
    *,
    thread: str | None = None,
    more_threads: tuple[str, ...] = (),
    decisive: tuple[str, ...] = (),
    variant_of: str | None = None,
    seen: bool = False,
) -> splits.Member:
    return splits.Member(
        case_id=case_id,
        trigger_id=trigger,
        thread_ids=(thread or f"t-{trigger}", *more_threads),
        decisive_ids=decisive,
        variant_of=variant_of,
        seen=seen,
    )


# Seen in development: two cases on one trigger, and one alone.
SEEN = [
    _case("A1", "m-1", decisive=("m-10",), seen=True),
    _case("E1", "m-1", decisive=("m-11",), seen=True),
    _case("C1", "m-2", decisive=("m-20", "m-21"), seen=True),
]
# New cases. N1 to N3 hang together and touch nothing seen.
NEW = [
    _case("N1", "m-50", decisive=("m-60",)),
    _case("N1x", "m-50", decisive=(), variant_of="N1"),
    _case("N2", "m-51", thread="t-m-50"),
    _case("N3", "m-52", decisive=("m-60",)),
    # Alone.
    _case("N4", "m-70", decisive=("m-71",)),
    # Related to seen cases: by a decisive mail, by the trigger being
    # the other's decisive mail, and as a variant.
    _case("N5", "m-80", decisive=("m-20",)),
    _case("N6", "m-10"),
    _case("N7", "m-90", variant_of="C1"),
    # Related to a seen case only through N5.
    _case("N8", "m-91", thread="t-m-80"),
]
EVERY = SEEN + NEW


def test_related_cases_are_one_group():
    grouped = splits.groups(EVERY)

    assert grouped == (
        ("A1", "E1", "N6"),
        ("C1", "N5", "N7", "N8"),
        ("N1", "N1x", "N2", "N3"),
        ("N4",),
    )


def test_each_way_of_being_related_joins_two_cases():
    alone = _case("X", "m-1")
    for other in (
        _case("Y", "m-1"),
        _case("Y", "m-2", thread="t-m-1"),
        _case("Y", "m-2", variant_of="X"),
        _case("Y", "m-2", decisive=("m-1",)),
    ):
        assert splits.groups([alone, other]) == (("X", "Y"),)
    shares_evidence = (
        _case("X", "m-1", decisive=("m-9",)),
        _case("Y", "m-2", decisive=("m-9",)),
    )
    assert splits.groups(shares_evidence) == (("X", "Y"),)
    # The trigger of one is in the thread of a decisive mail of the other.
    by_thread = (
        _case("X", "m-1", decisive=("m-9",), more_threads=("t-nine",)),
        _case("Y", "m-2", thread="t-nine"),
    )
    assert splits.groups(by_thread) == (("X", "Y"),)
    assert splits.groups([alone, _case("Y", "m-2")]) == (("X",), ("Y",))


def test_a_group_with_a_seen_case_is_for_development_all_of_it():
    split = splits.assign(EVERY)

    assert split.development == ("A1", "C1", "E1", "N5", "N6", "N7", "N8")
    assert split.held_out == ("N1", "N1x", "N2", "N3", "N4")
    assert split.of("N8") == splits.DEVELOPMENT
    assert split.of("N4") == splits.HELD_OUT


def test_no_group_is_ever_in_both_splits():
    split = splits.assign(EVERY)
    split_of = {
        case_id: split.of(case_id)
        for group in split.groups
        for case_id in group
    }

    assert splits.problems(split_of, EVERY) == []
    for group in split.groups:
        assert len({split.of(case_id) for case_id in group}) == 1
    assert set(split.development).isdisjoint(split.held_out)
    assert len(split.development) + len(split.held_out) == len(EVERY)


def test_a_held_out_case_shares_nothing_with_a_development_case():
    split = splits.assign(EVERY)
    by_id = {member.case_id: member for member in EVERY}

    def touched(case_id: str) -> set[str]:
        member = by_id[case_id]
        return {
            *(f"thread:{one}" for one in member.thread_ids),
            member.trigger_id,
            *member.decisive_ids,
        }

    for held, known in itertools.product(split.held_out, split.development):
        assert touched(held).isdisjoint(touched(known)), (held, known)
        assert by_id[held].variant_of != known
        assert by_id[known].variant_of != held


@pytest.mark.parametrize("seed", range(8))
def test_the_order_of_the_cases_changes_nothing(seed: int):
    shuffled = list(EVERY)
    random.Random(seed).shuffle(shuffled)

    assert splits.assign(shuffled) == splits.assign(EVERY)


def test_every_seen_case_stays_in_development():
    split = splits.assign(EVERY)

    assert {member.case_id for member in SEEN} <= set(split.development)
    assert splits.assign(SEEN).held_out == ()
    # With no seen case among them, new cases are all held out.
    unrelated = [one for one in NEW if one.variant_of != "C1"]
    assert splits.assign(unrelated).development == ()


def test_a_split_made_by_hand_is_checked():
    good = splits.assign(EVERY)
    split_of = {
        case_id: good.of(case_id) for group in good.groups for case_id in group
    }

    leak = split_of | {"N3": splits.DEVELOPMENT}
    seen_out = split_of | {"A1": splits.HELD_OUT}
    missing = {k: v for k, v in split_of.items() if k != "N4"}

    assert splits.problems(leak, EVERY) == [
        "related cases are in both splits: N1, N1x, N2, N3"
    ]
    assert splits.problems(seen_out, EVERY) == [
        "A1 was seen in development and is held out",
        "related cases are in both splits: A1, E1, N6",
    ]
    assert splits.problems(missing, EVERY) == ["N4 has no split"]


def test_two_cases_with_one_id_and_an_unknown_variant_are_refused():
    with pytest.raises(ValueError, match="same case_id"):
        splits.groups([_case("X", "m-1"), _case("X", "m-2")])
    with pytest.raises(ValueError, match="variant of GONE"):
        splits.groups([_case("X", "m-1", variant_of="GONE")])


def test_the_digest_of_a_split_does_not_depend_on_order():
    assert splits.ids_digest(["b", "a", "c"]) == splits.ids_digest(
        ["c", "b", "a"]
    )
    assert splits.ids_digest(["a"]) != splits.ids_digest(["a", "b"])


def test_the_17_seen_cases_are_all_development():
    config = settings.Settings(llm_model="test")
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    members = case_review.members(
        agent_cli.load_cases(config), mailbox, seen=True
    )

    split = splits.assign(members)

    assert len(split.development) == 17
    assert split.held_out == ()
    # A1 and E1 are one trigger with two goals.
    assert any({"A1", "E1"} <= set(group) for group in split.groups)
