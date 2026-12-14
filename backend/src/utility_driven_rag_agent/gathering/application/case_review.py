"""Getting cases reviewed by a person and split into two sets.

The split works on what cases are related through, so it needs the
thread of each trigger and each decisive mail from the mailbox.
"""

from collections.abc import Mapping, Sequence

import pydantic

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import review_sheets
from utility_driven_rag_agent.gathering.domain import splits


class UnknownMailError(Exception):
    """A case's trigger or decisive mail is not in the mailbox."""


def decisive_ids(case: grading.Case) -> tuple[str, ...]:
    """The mail a case names as needed or as superseded, in order."""
    needed = {one for group in case.critical_groups for one in group}
    return tuple(
        sorted(needed | set(case.critical_ids) | set(case.superseded_ids))
    )


def named_ids(case: grading.Case) -> tuple[str, ...]:
    """Every earlier mail a case names, noise included, in order."""
    return tuple(sorted({*decisive_ids(case), *case.noise_ids}))


def _squash(text: str) -> str:
    return " ".join(text.split())


def case_problems(
    case: grading.Case, store: gathering_service.MailStore
) -> list[str]:
    """What is wrong with a case as written, checked against the mailbox.

    These are the rules the development cases are held to. A line names
    the rule and mail ids only, never the text of a mail, so the result
    can be counted for a case nobody may read.

    Returns:
        One line per broken rule. Empty when the case is well formed.
    """
    found: list[str] = []
    trigger = store.find(case.trigger_id)
    if trigger is None:
        return [f"the trigger {case.trigger_id} is not in the mailbox"]
    if case.as_of != trigger.sent_at:
        found.append("as_of is not the time the trigger was sent")
    for message_id in named_ids(case):
        message = store.find(message_id)
        if message is None:
            found.append(f"{message_id} is not in the mailbox")
        elif message.sent_at >= case.as_of:
            found.append(f"{message_id} was not sent before the trigger")
    for message_id in (case.trigger_id, *named_ids(case)):
        if message_id not in case.quotes:
            found.append(f"{message_id} has no quote")
    for message_id, quote in sorted(case.quotes.items()):
        message = store.find(message_id)
        if message is None:
            continue
        text = " ".join((message.subject, message.body, message.quoted))
        if _squash(quote) not in _squash(text):
            found.append(f"the quote of {message_id} is not in that mail")
    groups = case.critical_groups
    if any(not group for group in groups):
        found.append("a group of needed mail is empty")
    if bool(groups) != bool(case.critical_ids):
        found.append("critical_ids and critical_groups do not go together")
    for message_id in case.critical_ids:
        if sum(message_id in group for group in groups) != 1:
            found.append(f"{message_id} does not lead exactly one group")
    if case.expect_no_gathering and (named_ids(case) or case.expect_gap):
        found.append("a case that needs no lookup names mail or a gap")
    if case.expect_gap and groups:
        found.append("a case that expects a gap names needed mail")
    return found


def members(
    cases: Sequence[grading.Case],
    store: gathering_service.MailStore,
    *,
    seen: bool,
    variant_of: Mapping[str, str] | None = None,
) -> list[splits.Member]:
    """What the split needs to know about each case.

    Args:
        cases: The cases.
        store: The mailbox, for the thread of each mail.
        seen: True when these cases were looked at during development.
        variant_of: For a case that is a variant of another, the id of
            that other case.

    Raises:
        UnknownMailError: A trigger or a decisive mail is not in the
            mailbox.
    """
    pairs = variant_of or {}
    found: list[splits.Member] = []
    for case in cases:
        decisive = decisive_ids(case)
        threads: set[str] = set()
        for message_id in (case.trigger_id, *decisive):
            message = store.find(message_id)
            if message is None:
                raise UnknownMailError(
                    f"{case.case_id}: {message_id} is not in the mailbox"
                )
            threads.add(message.thread_id)
        found.append(
            splits.Member(
                case_id=case.case_id,
                trigger_id=case.trigger_id,
                thread_ids=tuple(sorted(threads)),
                decisive_ids=decisive,
                variant_of=pairs.get(case.case_id),
                seen=seen,
            )
        )
    return found


class Division(pydantic.BaseModel, frozen=True):
    """The seen cases and the reviewed new ones, each in its split."""

    split: splits.Split
    # New cases related to a seen case. They join development.
    joined: tuple[grading.Case, ...]
    # New cases in groups of their own. Not to be looked at.
    held_out: tuple[grading.Case, ...]
    # New cases a reviewer has not accepted. They are in neither split.
    left_out: int


def divide(
    seen: Sequence[grading.Case],
    new: Sequence[grading.Case],
    store: gathering_service.MailStore,
    *,
    marks: Mapping[str, review_sheets.Mark],
    variant_of: Mapping[str, str] | None = None,
    unreviewed: bool = False,
) -> Division:
    """Splits the seen cases and the accepted new cases.

    Only a new case a reviewer accepted takes part. A seen case always
    does: it was looked at, reviewed or not, so it can never be held out.

    Args:
        seen: The development cases.
        new: New cases, not yet in any split.
        store: The mailbox.
        marks: The reviewer's marks on the new cases, by case id.
        variant_of: See `members`.
        unreviewed: Also take the new cases no reviewer has ticked yet.
            A rejected case never takes part. Whoever splits this way
            has to say that the cases were not reviewed by a person.

    Raises:
        ValueError: A new case has the id of a seen one, or the result
            has related cases in both splits.
    """
    seen_ids = {case.case_id for case in seen}
    if any(case.case_id in seen_ids for case in new):
        raise ValueError("a new case has the id of a seen case")
    taken = {review_sheets.ACCEPTED}
    if unreviewed:
        taken.add(review_sheets.OPEN)
    accepted = [
        case
        for case in new
        if marks.get(case.case_id, review_sheets.Mark()).status in taken
    ]
    every = members(seen, store, seen=True, variant_of=variant_of) + members(
        accepted, store, seen=False, variant_of=variant_of
    )
    split = splits.assign(every)
    wrong = splits.problems(
        {member.case_id: split.of(member.case_id) for member in every}, every
    )
    if wrong:
        raise ValueError("; ".join(wrong))
    return Division(
        split=split,
        joined=tuple(
            case for case in accepted if case.case_id in split.development
        ),
        held_out=tuple(
            case for case in accepted if case.case_id in split.held_out
        ),
        left_out=len(new) - len(accepted),
    )
