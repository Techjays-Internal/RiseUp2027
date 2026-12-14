"""The evidence brief a run hands back, and the rules the harness applies.

The shape follows `docs/problem/05-evidence-brief.md`. In this baseline the
model assigns each label while it writes the brief. That is weaker than the
target design, where a label is stored with each claim.
"""

from collections.abc import Set
import enum

import pydantic

# List entries that say "there is nothing here" instead of naming something.
_SAYS_NOTHING = frozenset({"", "none", "n/a", "na", "nothing", "no gaps"})


class Label(enum.StrEnum):
    """How the claim is known."""

    OBSERVED = "observed"
    STATED = "stated"
    INFERRED = "inferred"


class Status(enum.StrEnum):
    """Whether the claim still holds."""

    ACTIVE = "active"
    SUPERSEDED = "superseded"


class StopReason(enum.StrEnum):
    """Why a run ended."""

    FINISHED = "finished"
    MAX_STEPS = "max_steps"
    TIME_LIMIT = "time_limit"
    # The utility agent's item or evidence budget was spent.
    BUDGET = "budget"
    ERROR = "error"


class EvidenceItem(pydantic.BaseModel, frozen=True):
    """One thing from earlier mail that the reader must know."""

    claim: str = pydantic.Field(description="The fact, in one sentence.")
    why_it_matters: str = pydantic.Field(
        description="Why the reader needs it to handle the trigger."
    )
    label: Label = pydantic.Field(
        description=(
            "observed: the message itself shows it. stated: someone says "
            "it in a message. inferred: your own conclusion."
        )
    )
    status: Status = pydantic.Field(
        description="superseded if a later message replaced it, else active."
    )
    message_ids: list[str] = pydantic.Field(
        description="Ids of the messages it comes from, as a tool gave them."
    )


class Brief(pydantic.BaseModel, frozen=True):
    """The evidence brief. It informs. It does not reply or advise."""

    situation: str = pydantic.Field(description="One or two sentences.")
    evidence: list[EvidenceItem] = pydantic.Field(
        description="Most valuable first. Empty if nothing is needed."
    )
    conflicts: list[str] = pydantic.Field(
        description=(
            "Where the trigger and an earlier message, or two earlier "
            "messages, give different values for the same thing: both "
            "values and the message ids. Empty if none."
        )
    )
    gaps: list[str] = pydantic.Field(
        description="What is needed but was not found. Empty if none."
    )
    uncertain: list[str] = pydantic.Field(
        description="What the evidence does not settle. Empty if none."
    )


class Checked(pydantic.BaseModel, frozen=True):
    """A brief after the harness checked its sources."""

    brief: Brief
    dropped_ids: list[str]
    dropped_items: int


class RunFacts(pydantic.BaseModel, frozen=True):
    """What a run cost and why it stopped."""

    run_id: str
    # Which agent ran. Traces written before there were two say nothing,
    # and those are all from the baseline.
    agent: str = "baseline"
    model: str
    stop_reason: StopReason
    stop_detail: str
    model_calls: int
    tool_calls: int
    input_tokens: int
    output_tokens: int
    seconds: float
    max_steps: int
    time_limit_seconds: float
    as_of: str | None
    # Ids the tools handed to the model in this run.
    returned_ids: list[str]
    # Returned ids dated on or after `as_of`. Must be empty.
    late_ids: list[str]
    # Cited ids that no tool returned, removed by the harness.
    dropped_ids: list[str]
    dropped_items: int
    # The digest of the scoring config, for a run of the utility agent.
    scoring: str | None = None


def _named(entries: list[str]) -> list[str]:
    return [
        entry
        for entry in entries
        if entry.strip().strip(".").lower() not in _SAYS_NOTHING
    ]


def check_sources(brief: Brief, returned: Set[str]) -> Checked:
    """Keeps only evidence whose source a tool returned in this run.

    A cited id that no tool returned cannot be checked by the reader, so it
    is removed. An item left with no id is removed too. List entries that
    only say "none" are removed, so "GAPS: none" is not read as a gap.

    Args:
        brief: The brief as the model wrote it.
        returned: Every message id a tool handed to the model.

    Returns:
        The cleaned brief, and what was removed.
    """
    kept: list[EvidenceItem] = []
    dropped_ids: list[str] = []
    dropped_items = 0
    for item in brief.evidence:
        known = [i for i in item.message_ids if i in returned]
        dropped_ids += [i for i in item.message_ids if i not in returned]
        if known:
            kept.append(item.model_copy(update={"message_ids": known}))
        else:
            dropped_items += 1
    cleaned = Brief(
        situation=brief.situation,
        evidence=kept,
        conflicts=_named(brief.conflicts),
        gaps=_named(brief.gaps),
        uncertain=_named(brief.uncertain),
    )
    return Checked(
        brief=cleaned,
        dropped_ids=list(dict.fromkeys(dropped_ids)),
        dropped_items=dropped_items,
    )
