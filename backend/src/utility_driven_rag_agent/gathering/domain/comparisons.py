"""One trigger run by both agents, and what the two runs are held against.

A comparison runs the baseline, then the utility agent, on the same
trigger. Its proof table says, for every message that matters, where plain
search would have put it and what each agent did with it.
"""

from collections.abc import Sequence
import enum

import pydantic

from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import references


class ComparisonStatus(enum.StrEnum):
    """Whether a comparison is still going."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class Phase(enum.StrEnum):
    """What a comparison is doing right now."""

    WAITING = "waiting"
    PREPARING = "preparing"
    BASELINE = "baseline"
    UTILITY = "utility"
    COMPARING = "comparing"
    DONE = "done"


class Role(enum.StrEnum):
    """What a golden case says about a message."""

    CRITICAL = "critical"
    SUPERSEDED = "superseded"
    NOISE = "noise"


class ComparisonRequest(pydantic.BaseModel, frozen=True):
    """What to compare the agents on.

    Either a golden case, which brings its trigger, goal and `as_of`, or a
    trigger of one's own: free text or the id of a message.
    """

    case_id: str | None = None
    trigger: str = ""
    goal: str | None = None
    as_of: str | None = None


class AgentResult(pydantic.BaseModel, frozen=True):
    """One agent's finished run, without its steps and events.

    The steps and events are reported while the run goes on. The whole
    trace is in the file at `trace_path`.
    """

    agent: str
    run: briefs.RunFacts
    brief: briefs.Brief
    trace_path: str
    # Against the golden case, when the comparison ran one.
    grade: grading.Grade | None = None

    def cited_ids(self) -> list[str]:
        """Every message id the brief cites, in order, each once."""
        found: dict[str, None] = {}
        for item in self.brief.evidence:
            found.update(dict.fromkeys(item.message_ids))
        return list(found)


class Involvement(pydantic.BaseModel, frozen=True):
    """What one agent did with a message.

    `retrieved` means it reached the model that writes the brief: a tool
    returned it to the baseline, or the utility agent took it.
    """

    retrieved: bool
    cited: bool


class ProofRow(pydantic.BaseModel, frozen=True):
    """One message: where plain search puts it, and what each agent did."""

    message_id: str
    sent_at: str
    sender: str
    subject: str
    role: Role | None
    rank: references.SearchRank
    baseline: Involvement
    utility: Involvement


class Proof(pydantic.BaseModel, frozen=True):
    """The proof table of one comparison."""

    rows: list[ProofRow]
    # The embedding model behind the semantic ranks. None: no index was
    # built, and the rows say nothing about semantic search.
    semantic_model: str | None
    top: int = references.TOP


def roles(case: grading.Case | None) -> dict[str, Role]:
    """What the golden case says about each message it names."""
    if case is None:
        return {}
    found: dict[str, Role] = {}
    for message_id in case.noise_ids:
        found[message_id] = Role.NOISE
    for message_id in case.superseded_ids:
        found[message_id] = Role.SUPERSEDED
    for group in [case.critical_ids, *case.critical_groups]:
        for message_id in group:
            found[message_id] = Role.CRITICAL
    return found


def proof_ids(
    case: grading.Case | None, baseline: AgentResult, utility: AgentResult
) -> list[str]:
    """The messages the proof table shows, each once.

    First what the golden case names, then what the utility agent took,
    then what either brief cites.
    """
    named = roles(case)
    ordered = [
        *(key for key, role in named.items() if role is Role.CRITICAL),
        *(key for key, role in named.items() if role is Role.SUPERSEDED),
        *(key for key, role in named.items() if role is Role.NOISE),
        *utility.run.returned_ids,
        *utility.cited_ids(),
        *baseline.cited_ids(),
    ]
    return list(dict.fromkeys(ordered))


def _involved(result: AgentResult, message_id: str) -> Involvement:
    return Involvement(
        retrieved=message_id in result.run.returned_ids,
        cited=message_id in result.cited_ids(),
    )


def proof_rows(
    messages: Sequence[mail.Message],
    ranks: Sequence[references.SearchRank],
    case: grading.Case | None,
    baseline: AgentResult,
    utility: AgentResult,
) -> list[ProofRow]:
    """Builds the proof table.

    Args:
        messages: The messages to show, in order.
        ranks: One rank per message, in the same order.
        case: The golden case, when the comparison ran one.
        baseline: The baseline's finished run.
        utility: The utility agent's finished run.
    """
    named = roles(case)
    return [
        ProofRow(
            message_id=message.id,
            sent_at=message.sent_at,
            sender=message.sender,
            subject=message.subject,
            role=named.get(message.id),
            rank=rank,
            baseline=_involved(baseline, message.id),
            utility=_involved(utility, message.id),
        )
        for message, rank in zip(messages, ranks, strict=True)
    ]
