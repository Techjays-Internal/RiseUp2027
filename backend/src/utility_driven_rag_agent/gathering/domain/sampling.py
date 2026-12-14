"""Picking a small set of mail that looks like the whole mailbox.

Used to time the compiler before running it on everything: the sample
must hold short and long mail, and mail from small and large threads,
in the mailbox's own proportions. Then seconds per mail in the sample
is a fair guess for the rest.
"""

from collections.abc import Sequence
import hashlib

from utility_driven_rag_agent.gathering.domain import mail

# Upper bounds, in characters of body plus quoted text. Above the last: long.
LENGTH_BOUNDS = (300, 1000, 3000)
# Upper bounds, in mails of the thread. Above the last: a large thread.
THREAD_BOUNDS = (1, 5)


def _bucket(value: int, bounds: Sequence[int]) -> int:
    for index, bound in enumerate(bounds):
        if value <= bound:
            return index
    return len(bounds)


def strata(
    messages: Sequence[mail.Message],
) -> dict[tuple[int, int], list[mail.Message]]:
    """Groups mail by length bucket and thread-size bucket."""
    sizes: dict[str, int] = {}
    for message in messages:
        sizes[message.thread_id] = sizes.get(message.thread_id, 0) + 1
    groups: dict[tuple[int, int], list[mail.Message]] = {}
    for message in messages:
        key = (
            _bucket(len(message.body) + len(message.quoted), LENGTH_BOUNDS),
            _bucket(sizes[message.thread_id], THREAD_BOUNDS),
        )
        groups.setdefault(key, []).append(message)
    return groups


def _order(message_id: str, seed: int) -> str:
    return hashlib.sha256(f"{seed}:{message_id}".encode()).hexdigest()


def representative(
    messages: Sequence[mail.Message], count: int, *, seed: int
) -> list[mail.Message]:
    """Picks `count` mails spread over lengths and thread sizes.

    Places follow the groups' sizes, and every group that holds mail
    gets at least one. Inside a group the choice depends only on the seed
    and the message ids, so the same call always gives the same mails.

    Args:
        messages: The mailbox.
        count: How many to pick.
        seed: Changes which mails are picked, not how many per group.

    Returns:
        The picked mails, oldest first.

    Raises:
        ValueError: When there are fewer mails, or fewer places than
            groups.
    """
    groups = strata(messages)
    if count > len(messages) or count < len(groups):
        raise ValueError(
            f"Cannot pick {count} of {len(messages)} mails "
            f"in {len(groups)} groups."
        )
    keys = sorted(groups)
    shares = {key: count * len(groups[key]) / len(messages) for key in keys}
    places = {key: int(shares[key]) for key in keys}
    # Largest remainders take what rounding down left over.
    by_remainder = sorted(
        keys, key=lambda key: (-(shares[key] - int(shares[key])), key)
    )
    for key in by_remainder[: count - sum(places.values())]:
        places[key] += 1
    # A group too small to earn a place takes one from the largest.
    for key in keys:
        if places[key] == 0:
            largest = max(keys, key=lambda one: (places[one], one))
            places[largest] -= 1
            places[key] = 1
    picked: list[mail.Message] = []
    for key in keys:
        ordered = sorted(
            groups[key], key=lambda message: _order(message.id, seed)
        )
        picked += ordered[: places[key]]
    return sorted(picked, key=lambda message: (message.sent_at, message.id))
