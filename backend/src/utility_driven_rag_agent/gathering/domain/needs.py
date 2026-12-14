"""The needs a trigger may have, and how well the run has covered each.

A need is a kind of information that might matter for a trigger. The five
kinds and what a miss costs come from `docs/problem/04`. The model reads
the trigger once and says how likely each need matters (`Reading`). From
then on a need is three numbers: how likely it matters, what a miss costs,
and how well the items taken so far cover it (`NeedState`).
"""

import enum

import pydantic


class NeedKind(enum.StrEnum):
    """The five kinds of need, most costly to miss first."""

    COMMITMENTS = "commitments"
    REQUESTS = "requests"
    STATE = "state"
    TONE = "tone"
    BACKGROUND = "background"


class Level(enum.StrEnum):
    """How likely a need matters for a trigger, as the model says it."""

    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class NeedReading(pydantic.BaseModel, frozen=True):
    """What the model says about one need."""

    likelihood: Level = pydantic.Field(
        description=(
            "none: handling the trigger does not depend on this. low: "
            "unlikely. medium: it may. high: it clearly does."
        )
    )
    queries: list[str] = pydantic.Field(
        description=(
            "At most two keyword searches that would find it in earlier "
            "mail: names, companies, contract numbers and amounts exactly "
            "as written. Empty when the likelihood is none."
        )
    )


class Reading(pydantic.BaseModel, frozen=True):
    """The model's one reading of the trigger: the situation and the needs.

    The five needs are fixed fields and not a list, so the model always
    answers for all of them.
    """

    situation: str = pydantic.Field(description="One sentence.")
    commitments: NeedReading = pydantic.Field(
        description=(
            "Earlier promises or agreements, by the mailbox owner or to "
            "them, that handling the trigger must not break."
        )
    )
    requests: NeedReading = pydantic.Field(
        description="Earlier open requests or deadlines the trigger touches."
    )
    state: NeedReading = pydantic.Field(
        description=(
            "Earlier figures, dates, terms or decisions about the same "
            "deal, contract or account, which the trigger may repeat, "
            "change or contradict."
        )
    )
    tone: NeedReading = pydantic.Field(
        description="The history with this person, where it changes a reply."
    )
    background: NeedReading = pydantic.Field(
        description="General background, useful only if nothing else is known."
    )

    def by_need(self) -> list[tuple[NeedKind, NeedReading]]:
        """Every need with what the model said about it, in a fixed order."""
        return [
            (NeedKind.COMMITMENTS, self.commitments),
            (NeedKind.REQUESTS, self.requests),
            (NeedKind.STATE, self.state),
            (NeedKind.TONE, self.tone),
            (NeedKind.BACKGROUND, self.background),
        ]

    def needs_nothing(self) -> bool:
        """True when the model rated every need as none."""
        return all(need.likelihood is Level.NONE for _, need in self.by_need())


class NeedState(pydantic.BaseModel, frozen=True):
    """One need during a run.

    In the terms of `docs/problem/04`: `likelihood` is q, `miss_cost` is L
    and `coverage` is c(S), from 0 to 1.
    """

    kind: NeedKind
    likelihood: float
    miss_cost: float
    coverage: float
    queries: list[str]


def fallback() -> Reading:
    """The reading used when the model gave none: every need may matter.

    A run with this reading gathers. That is the safe side: a failed
    reading must not pass as "nothing is needed".
    """
    medium = NeedReading(likelihood=Level.MEDIUM, queries=[])
    return Reading(
        situation="The trigger could not be read, so every need is assumed.",
        commitments=medium,
        requests=medium,
        state=medium,
        tone=medium,
        background=medium,
    )


def cover(state: NeedState, evidence: float) -> NeedState:
    """The need after taking an item: c becomes 1 - (1 - c) * (1 - p).

    Args:
        state: The need before the item was taken.
        evidence: p, how likely the item gives trustworthy evidence for it.
    """
    coverage = 1 - (1 - state.coverage) * (1 - evidence)
    return state.model_copy(update={"coverage": coverage})
