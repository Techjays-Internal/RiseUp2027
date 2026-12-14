"""Choosing the mail of a development snapshot.

Compiling the whole mailbox takes hours. Until that is done, the arms
are tried on a fixed part of it: a few hundred mails picked once, by
rules, and never changed afterwards. Search and memory are both held to
exactly these mails, so every arm sees the same small world.

The rules, in order. A mail is taken by the first rule that wants it,
and keeps every reason that applies:

1. case: mail a development case names, as its trigger or as evidence.
2. thread: the rest of the threads of that mail.
3. history: mail about what the A1 and E1 cases turn on, found by
   words: the contract number in both spellings and the counterparty
   under both names.
4. compiled: mail the compiler has read already.
5. spread: mail from the rest of the mailbox, spread over lengths and
   thread sizes, until the limit is reached.

Rules 1 to 4 are never cut. If they want more than the limit, that is an
error, not a smaller set.
"""

from collections.abc import Iterable, Sequence
import hashlib
import re

import pydantic

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import sampling

CASE = "case"
THREAD = "thread"
HISTORY = "history"
COMPILED = "compiled"
SPREAD = "spread"
REASONS: tuple[str, ...] = (CASE, THREAD, HISTORY, COMPILED, SPREAD)

# A1 and E1 share a trigger about one contract with one counterparty.
# Contract 125008 is also written 1250-08. Boston Gas is Keyspan.
A1_E1_HISTORY = (r"\b1250-?08\b", r"boston gas", r"keyspan")


class Member(pydantic.BaseModel, frozen=True):
    """One mail of the subset and every rule that wants it, in rule order."""

    message_id: str
    reasons: tuple[str, ...]


class Subset(pydantic.BaseModel, frozen=True):
    """The chosen mail, by id."""

    limit: int
    seed: int
    history_patterns: tuple[str, ...]
    members: tuple[Member, ...]

    @property
    def ids(self) -> tuple[str, ...]:
        """The ids, sorted."""
        return tuple(member.message_id for member in self.members)

    def taken_by(self) -> dict[str, int]:
        """How many mails each rule took: the first rule that wanted it."""
        counts: dict[str, int] = dict.fromkeys(REASONS, 0)
        for member in self.members:
            counts[member.reasons[0]] += 1
        return counts

    def wanted_by(self) -> dict[str, int]:
        """How many mails each rule wanted, taken by it or by an earlier one."""
        counts: dict[str, int] = dict.fromkeys(REASONS, 0)
        for member in self.members:
            for reason in member.reasons:
                counts[reason] += 1
        return counts


def ids_digest(message_ids: Iterable[str]) -> str:
    """One fingerprint for a set of message ids, whatever their order."""
    return hashlib.sha256("\n".join(sorted(message_ids)).encode()).hexdigest()


def development(
    messages: Sequence[mail.Message],
    *,
    case_ids: Iterable[str],
    compiled_ids: Iterable[str],
    history_patterns: Sequence[str],
    limit: int,
    seed: int,
) -> Subset:
    """Picks the mail of a development snapshot.

    The answer depends only on the arguments: the same mailbox, cases,
    compiled mail, patterns, limit and seed give the same mails.

    Args:
        messages: The mailbox.
        case_ids: Mail the development cases name.
        compiled_ids: Mail the compiler has read.
        history_patterns: Regular expressions, matched without regard to
            case against a mail's subject, own text and quoted text.
        limit: The most mails to pick.
        seed: Decides which mails fill the remaining places.

    Raises:
        ValueError: A named or compiled id is not in the mailbox, or the
            first four rules want more than the limit.
    """
    by_id = {message.id: message for message in messages}
    cases = set(case_ids)
    compiled = set(compiled_ids)
    unknown = sorted((cases | compiled) - set(by_id))
    if unknown:
        raise ValueError(f"Not in the mailbox: {', '.join(unknown[:5])}.")
    threads = {by_id[message_id].thread_id for message_id in cases}
    patterns = [re.compile(one, re.IGNORECASE) for one in history_patterns]

    reasons: dict[str, list[str]] = {}
    for message in messages:
        found: list[str] = []
        if message.id in cases:
            found.append(CASE)
        elif message.thread_id in threads:
            found.append(THREAD)
        text = f"{message.subject}\n{message.body}\n{message.quoted}"
        if any(pattern.search(text) for pattern in patterns):
            found.append(HISTORY)
        if message.id in compiled:
            found.append(COMPILED)
        if found:
            reasons[message.id] = found
    if len(reasons) > limit:
        raise ValueError(
            f"The rules want {len(reasons)} mails, the limit is {limit}."
        )

    rest = [message for message in messages if message.id not in reasons]
    places = limit - len(reasons)
    if places and rest:
        for message in sampling.representative(
            rest, min(places, len(rest)), seed=seed
        ):
            reasons[message.id] = [SPREAD]
    return Subset(
        limit=limit,
        seed=seed,
        history_patterns=tuple(history_patterns),
        members=tuple(
            Member(message_id=message_id, reasons=tuple(reasons[message_id]))
            for message_id in sorted(reasons)
        ),
    )
