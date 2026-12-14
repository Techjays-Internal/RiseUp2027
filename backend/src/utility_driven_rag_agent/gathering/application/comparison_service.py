"""Comparing the two agents on one trigger, and the ports that needs.

A comparison runs in the background. The page starts one, then asks again
and again what has happened since the last event it saw.
"""

from collections.abc import Callable, Sequence
from typing import Protocol
import uuid

import pydantic

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import comparisons
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.shared import errors


class Setup(pydantic.BaseModel, frozen=True):
    """What both runs of a comparison start from.

    The two runs get the same request and each its own run id.
    """

    baseline: gathering_service.PreparedRun
    utility: gathering_service.PreparedRun
    case: grading.Case | None
    owner: str
    model: str
    # How many tokens the model reads at most, for the page.
    context_tokens: int


class Progress(pydantic.BaseModel, frozen=True):
    """Where a comparison is, and the events after a cursor.

    `events` holds the events from position `cursor` on, of both agents in
    the order they happened. Ask again with `next_cursor` for what is new.
    """

    phase: comparisons.Phase = comparisons.Phase.WAITING
    case_id: str | None = None
    # The resolved trigger, goal, `as_of` and limits, once known.
    request: gathering_service.RunRequest | None = None
    owner: str = ""
    model: str = ""
    context_tokens: int = 0
    events: list[traces.RunEvent] = pydantic.Field(
        default_factory=list[traces.RunEvent]
    )
    next_cursor: int = 0
    baseline: comparisons.AgentResult | None = None
    utility: comparisons.AgentResult | None = None
    proof: comparisons.Proof | None = None
    # Why nothing more will come, for a comparison that failed.
    error: str = ""


class Comparison(pydantic.BaseModel, frozen=True):
    """A comparison as the page sees it."""

    id: str
    status: comparisons.ComparisonStatus
    progress: Progress


class CaseSummary(pydantic.BaseModel, frozen=True):
    """A golden case, as the page lists it."""

    case_id: str
    behaviour: str
    trigger_id: str
    as_of: str
    goal: str
    sender: str
    subject: str
    expect_no_gathering: bool
    expect_gap: bool
    expect_conflict: bool


class ComparisonRunner(Protocol):
    """Port: something that runs comparisons in the background."""

    async def start(
        self, comparison_id: str, request: comparisons.ComparisonRequest
    ) -> None:
        """Starts a comparison under the given id and returns at once."""
        ...

    async def fetch(self, comparison_id: str, cursor: int) -> Comparison:
        """Returns a comparison's state and its events from `cursor` on.

        Raises:
            utility_driven_rag_agent.shared.errors.NotFoundError: No
                comparison has this id.
        """
        ...


def _new_id() -> str:
    return f"comparison-{uuid.uuid4()}"


class ComparisonService:
    """Use cases of the comparison page."""

    def __init__(
        self,
        runner: ComparisonRunner,
        store: gathering_service.MailStore,
        cases: Sequence[grading.Case],
        new_id: Callable[[], str] = _new_id,
    ) -> None:
        """Initializes the service.

        Args:
            runner: The adapter that runs comparisons.
            store: The mailbox, for showing one message.
            cases: The golden set.
            new_id: Makes the id of a new comparison.
        """
        self._runner = runner
        self._store = store
        self._cases = {case.case_id: case for case in cases}
        self._new_id = new_id

    def list_cases(self) -> list[CaseSummary]:
        """The golden cases, in the order of the file."""
        found: list[CaseSummary] = []
        for case in self._cases.values():
            trigger = self._store.find(case.trigger_id)
            found.append(
                CaseSummary(
                    case_id=case.case_id,
                    behaviour=case.behaviour,
                    trigger_id=case.trigger_id,
                    as_of=case.as_of,
                    goal=case.goal,
                    sender=trigger.sender if trigger is not None else "",
                    subject=trigger.subject if trigger is not None else "",
                    expect_no_gathering=case.expect_no_gathering,
                    expect_gap=case.expect_gap,
                    expect_conflict=case.expect_conflict,
                )
            )
        return found

    async def start(self, request: comparisons.ComparisonRequest) -> str:
        """Starts a comparison and returns its id without waiting.

        Raises:
            errors.NotFoundError: The request names a case that is not in
                the golden set.
            errors.InvalidRequestError: The request has neither a case nor
                a trigger.
        """
        if request.case_id is not None:
            if request.case_id not in self._cases:
                raise errors.NotFoundError(f"No case {request.case_id!r}.")
        elif not request.trigger.strip():
            raise errors.InvalidRequestError(
                "Give a case, or a trigger: free text or a message id."
            )
        comparison_id = self._new_id()
        await self._runner.start(comparison_id, request)
        return comparison_id

    async def fetch(self, comparison_id: str, cursor: int = 0) -> Comparison:
        """Returns a comparison's state and its events from `cursor` on.

        Raises:
            errors.NotFoundError: No comparison has this id.
        """
        return await self._runner.fetch(comparison_id, max(cursor, 0))

    def message(self, message_id: str) -> mail.Message:
        """Returns one message of the mailbox.

        Raises:
            errors.NotFoundError: No message has this id.
        """
        found = self._store.find(message_id.strip())
        if found is None:
            raise errors.NotFoundError(f"No message {message_id!r}.")
        return found


def resolve(
    request: comparisons.ComparisonRequest, cases: Sequence[grading.Case]
) -> tuple[comparisons.ComparisonRequest, grading.Case | None]:
    """Fills a request from its golden case, when it names one.

    Returns:
        The request with the case's trigger, goal and `as_of`, and the
        case. A request without a case comes back as it is, with None.

    Raises:
        errors.NotFoundError: The request names an unknown case.
    """
    if request.case_id is None:
        return request, None
    for case in cases:
        if case.case_id == request.case_id:
            filled = comparisons.ComparisonRequest(
                case_id=case.case_id,
                trigger=case.trigger_id,
                goal=case.goal,
                as_of=case.as_of,
            )
            return filled, case
    raise errors.NotFoundError(f"No case {request.case_id!r}.")
