"""Which cases are for development and which are held out.

Development cases are looked at while the arms are built and tuned. The
held-out cases are run once, at the end. That one run means something
only if nothing learned in development says anything about a held-out
case. So related cases go to the same split, whole groups at a time.

Two cases are related when one of these holds:

- one is a variant of the other (the same case with evidence withheld),
- they share a decisive mail: the trigger of one, or a mail one names as
  needed or as superseded, is such a mail of the other,
- a decisive mail of one is in the same thread as a decisive mail of the
  other. A change that fixes one thread in development would otherwise
  be measured again on a held-out case about that thread.

Mail a case names only as noise relates nothing: it is mail the case
says to leave out.

Being related carries over: if A is related to B and B to C, all three
are one group.

A group goes to development when one of its cases was already seen in
development. Every other group is new and independent, and is held out.
"""

from collections.abc import Iterable, Mapping, Sequence
import hashlib

import pydantic

DEVELOPMENT = "development"
HELD_OUT = "held_out"


class Member(pydantic.BaseModel, frozen=True):
    """What the split needs to know about one case."""

    case_id: str = pydantic.Field(min_length=1)
    trigger_id: str = pydantic.Field(min_length=1)
    # The threads of the trigger and of the decisive mail.
    thread_ids: tuple[str, ...] = pydantic.Field(min_length=1)
    # Mail the case names as needed or as superseded.
    decisive_ids: tuple[str, ...] = ()
    # The case this one is a variant of, when it is one.
    variant_of: str | None = None
    # True for a case that was looked at during development.
    seen: bool = False


class Split(pydantic.BaseModel, frozen=True):
    """The groups of related cases and the split each case is in."""

    # Each group's ids in order, and the groups in order of their first id.
    groups: tuple[tuple[str, ...], ...]
    development: tuple[str, ...]
    held_out: tuple[str, ...]

    def of(self, case_id: str) -> str:
        """The split one case is in."""
        return DEVELOPMENT if case_id in self.development else HELD_OUT


def ids_digest(ids: Iterable[str]) -> str:
    """A fingerprint of a set of ids, whatever order they come in."""
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()


def _keys(member: Member) -> list[str]:
    """What a case is related through. Two cases sharing a key are related."""
    return [
        *(f"thread:{one}" for one in sorted(set(member.thread_ids))),
        *(
            f"mail:{one}"
            for one in sorted({member.trigger_id, *member.decisive_ids})
        ),
    ]


def groups(members: Sequence[Member]) -> tuple[tuple[str, ...], ...]:
    """Puts related cases together.

    The result does not depend on the order the cases come in.

    Raises:
        ValueError: Two cases have one id, or a case is a variant of a
            case that is not among them.
    """
    by_id = {member.case_id: member for member in members}
    if len(by_id) != len(members):
        raise ValueError("two cases have the same case_id")
    root = {case_id: case_id for case_id in by_id}

    def find(case_id: str) -> str:
        while root[case_id] != case_id:
            root[case_id] = root[root[case_id]]
            case_id = root[case_id]
        return case_id

    def join(one: str, other: str) -> None:
        first, second = sorted((find(one), find(other)))
        root[second] = first

    holder: dict[str, str] = {}
    for case_id in sorted(by_id):
        member = by_id[case_id]
        if member.variant_of is not None:
            if member.variant_of not in by_id:
                raise ValueError(
                    f"{case_id} is a variant of {member.variant_of}, "
                    "which is not among the cases"
                )
            join(case_id, member.variant_of)
        for key in _keys(member):
            if key in holder:
                join(case_id, holder[key])
            else:
                holder[key] = case_id
    grouped: dict[str, list[str]] = {}
    for case_id in sorted(by_id):
        grouped.setdefault(find(case_id), []).append(case_id)
    return tuple(sorted(tuple(group) for group in grouped.values()))


def assign(members: Sequence[Member]) -> Split:
    """Gives every case its split, whole groups at a time.

    A group with a seen case is for development. Every other group is
    held out.
    """
    seen = {member.case_id for member in members if member.seen}
    grouped = groups(members)
    development: list[str] = []
    held_out: list[str] = []
    for group in grouped:
        (development if seen & set(group) else held_out).extend(group)
    return Split(
        groups=grouped,
        development=tuple(sorted(development)),
        held_out=tuple(sorted(held_out)),
    )


def problems(
    split_of: Mapping[str, str], members: Sequence[Member]
) -> list[str]:
    """What is wrong with a given assignment of cases to splits.

    Checks an assignment from anywhere, also one made by hand: every
    case has a split, a seen case is never held out, and no group of
    related cases is in both.

    Returns:
        One line per problem. Empty when the splits are apart.
    """
    found: list[str] = []
    for member in members:
        where = split_of.get(member.case_id)
        if where not in (DEVELOPMENT, HELD_OUT):
            found.append(f"{member.case_id} has no split")
        elif member.seen and where == HELD_OUT:
            found.append(
                f"{member.case_id} was seen in development and is held out"
            )
    for group in groups(members):
        places = {split_of.get(case_id) for case_id in group}
        if DEVELOPMENT in places and HELD_OUT in places:
            found.append(
                f"related cases are in both splits: {', '.join(group)}"
            )
    return found
