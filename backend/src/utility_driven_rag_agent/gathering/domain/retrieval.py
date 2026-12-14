"""Shared retrieval: who may be found, and how two rankings become one.

Every arm of the experiment searches through the same two paths: words
(BM25 over full text) and meaning (vectors). Both paths start from the
same set of mail the run is allowed to see. That set is fixed before any
ranking, so mail the run may not see can never push other mail down a
list.

The two ranked lists are merged by reciprocal rank fusion: a mail scores
1 / (60 + its rank) in each list it is in, and the scores add up. Ties
go to the smaller message id, so the same search always gives the same
order.
"""

from collections.abc import Sequence

import pydantic

from utility_driven_rag_agent.gathering.domain import mail

# The constant of reciprocal rank fusion. 60 is the value of the paper
# that introduced it, and the usual default.
RRF_K = 60
# The usual BM25 settings, the same as the older agents' keyword search
# (`domain/mail.py`). Not tuned on any case.
BM25_K1 = 1.5
BM25_B = 0.75
# How many mails each path returns, and how many the merged list keeps.
PATH_LIMIT = 50
FUSED_LIMIT = 20
# How much of a query text is searched with, the same as a mail's
# embedded text.
QUERY_CHARS = 4000


class Eligibility(pydantic.BaseModel, frozen=True):
    """The mail a run may see. Applied before ranking, on every path.

    `cutoff` is strict: mail sent at exactly that time is out. So the
    trigger itself, and anything sent in the same second, cannot be
    found. None means no cutoff, for a free-text trigger with no date.
    """

    mailbox: str
    access_scopes: tuple[str, ...]
    cutoff: str | None
    # When set, only these mails exist: a frozen development snapshot.
    snapshot_ids: tuple[str, ...] | None = None
    # Mail taken out on purpose, such as the trigger or a withheld fact.
    excluded_ids: tuple[str, ...] = ()


class Hit(pydantic.BaseModel, frozen=True):
    """One mail on one path's ranked list. `rank` starts at 1."""

    message_id: str
    rank: int = pydantic.Field(ge=1)
    score: float


class Fused(pydantic.BaseModel, frozen=True):
    """One mail on the merged list, with where each path ranked it."""

    message_id: str
    rank: int = pydantic.Field(ge=1)
    score: float
    text_rank: int | None
    vector_rank: int | None


def fuse(
    text: Sequence[Hit],
    vector: Sequence[Hit],
    *,
    limit: int = FUSED_LIMIT,
    k: int = RRF_K,
) -> list[Fused]:
    """Merges two ranked lists by reciprocal rank fusion.

    Args:
        text: The full-text path's list.
        vector: The vector path's list.
        limit: How many of the merged list to keep.
        k: The fusion constant.

    Returns:
        The merged list, best first. Equal scores are ordered by
        message id.
    """
    text_ranks = {hit.message_id: hit.rank for hit in text}
    vector_ranks = {hit.message_id: hit.rank for hit in vector}
    scores: dict[str, float] = {}
    for ranks in (text_ranks, vector_ranks):
        for message_id, rank in ranks.items():
            scores[message_id] = scores.get(message_id, 0.0) + 1 / (k + rank)
    ordered = sorted(scores, key=lambda found: (-scores[found], found))
    return [
        Fused(
            message_id=message_id,
            rank=rank,
            score=scores[message_id],
            text_rank=text_ranks.get(message_id),
            vector_rank=vector_ranks.get(message_id),
        )
        for rank, message_id in enumerate(ordered[:limit], start=1)
    ]


def usable(
    fused: Sequence[Fused],
    fetched: Sequence[mail.Message],
    eligible: Eligibility,
) -> tuple[list[mail.Message], list[str]]:
    """The fetched mail a run may use, best first, and what was wrong.

    A search is trusted for its ranking and for nothing else. What it
    hands back is held to the merged list and to the eligibility again,
    so a broken or hostile search cannot add mail nobody ranked, show
    later mail, or change the order the packer walks.

    Args:
        fused: The merged list.
        fetched: The mail the search handed back for that list.
        eligible: What the run may see.

    Returns:
        One mail per ranked id that came back and is allowed, in rank
        order. Then one line per thing left out, and per ranked mail
        that did not come back. Both lists empty lines when all is well.
    """
    ranked = list(dict.fromkeys(hit.message_id for hit in fused))
    allowed = (
        None if eligible.snapshot_ids is None else set(eligible.snapshot_ids)
    )
    kept: dict[str, mail.Message] = {}
    problems: list[str] = []
    refused: set[str] = set()
    for message in fetched:
        why = ""
        if message.id not in ranked:
            why = "was returned and no search ranked it"
        elif message.id in kept:
            why = "was returned twice"
        elif eligible.cutoff is not None and message.sent_at >= eligible.cutoff:
            why = f"was sent at {message.sent_at}, not before the cutoff"
        elif message.id in eligible.excluded_ids:
            why = "is excluded and was returned"
        elif allowed is not None and message.id not in allowed:
            why = "is outside the snapshot"
        if why:
            problems.append(f"{message.id} {why}")
            refused.add(message.id)
        else:
            kept[message.id] = message
    problems += [
        f"{one} was ranked and not returned"
        for one in ranked
        if one not in kept and one not in refused
    ]
    return [kept[one] for one in ranked if one in kept], problems
