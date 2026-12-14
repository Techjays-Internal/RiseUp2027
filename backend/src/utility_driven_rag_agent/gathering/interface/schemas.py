"""Request and response shapes of the gathering routes.

The requests are classes of their own. The responses are not: the page is
a view of a run's events and results, so it gets those models as they are.
A copy of each (some twenty classes) would change in step with them and
protect nothing.
"""

import pydantic

from utility_driven_rag_agent.gathering.domain import comparisons

MAX_TRIGGER_LENGTH = 4000
MAX_GOAL_LENGTH = 1000


class StartComparisonRequest(pydantic.BaseModel):
    """Body of `POST /comparisons`.

    Give `case_id`, or a `trigger` of your own: free text or the id of a
    message. `goal` and `as_of` only count with a trigger of your own.
    """

    case_id: str | None = None
    trigger: str = pydantic.Field(default="", max_length=MAX_TRIGGER_LENGTH)
    goal: str | None = pydantic.Field(default=None, max_length=MAX_GOAL_LENGTH)
    as_of: str | None = None

    def to_domain(self) -> comparisons.ComparisonRequest:
        """The request as the use case takes it. Blank counts as absent."""
        return comparisons.ComparisonRequest(
            case_id=(self.case_id or "").strip() or None,
            trigger=self.trigger.strip(),
            goal=(self.goal or "").strip() or None,
            as_of=(self.as_of or "").strip() or None,
        )


class ComparisonStarted(pydantic.BaseModel):
    """Answer to `POST /comparisons`: the id to follow the run with."""

    id: str
