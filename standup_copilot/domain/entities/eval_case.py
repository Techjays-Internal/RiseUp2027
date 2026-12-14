"""Eval entities: hand-labelled expectations and the graded outcome of a case."""
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from standup_copilot.domain.entities.extraction import ItemType, Status
from standup_copilot.domain.entities.failure_category import FailureCategory
from standup_copilot.domain.entities.tracker_item import TrackerItem

ANY_DUE_DATE = "any"


class ExpectedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: ItemType | list[ItemType]
    owner: str | list[str] | None = None
    due_date: str | None | list[str | None] = ANY_DUE_DATE
    status: Status | list[Status] = "new"
    tracker_id: int | None = None
    summary_keywords: list[str] = []

    @model_validator(mode="after")
    def _check_list_fields(self) -> "ExpectedItem":
        for name in ("type", "owner", "due_date", "status"):
            value = getattr(self, name)
            if isinstance(value, list) and len(value) < 1:
                raise ValueError(f"{name} must not be an empty list")
        if isinstance(self.due_date, list) and ANY_DUE_DATE in self.due_date:
            raise ValueError(f"'{ANY_DUE_DATE}' is only valid on its own, not inside a list")
        return self

    @model_validator(mode="after")
    def _tracker_id_when_never_new(self) -> "ExpectedItem":
        statuses = self.status if isinstance(self.status, list) else [self.status]
        if statuses and all(s != "new" for s in statuses) and self.tracker_id is None:
            raise ValueError(
                "tracker_id is required when every allowed status is update or resolved"
            )
        return self


class TrackerExpectation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    open_ids: list[int] | None = None
    resolved_ids: list[int] | None = None
    row_count: int | None = None


class EvalCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    meeting_date: date
    category: FailureCategory  # the failure this case is there to catch
    tags: list[str] = []
    items: list[ExpectedItem]
    optional_items: list[ExpectedItem] = []
    max_extra_items: int = 1
    tracker_after: TrackerExpectation | None = None
    transcript: str
    seed: list[TrackerItem] = []


@dataclass
class CaseResult:
    case_id: str
    verdict: Literal["pass", "fail", "error"]
    reasons: list[str] = field(default_factory=list)
    matched: int = 0
    expected: int = 0
    extras: int = 0
    steps: int = 0
    tokens_in: int | None = None
    tokens_out: int | None = None
    latency_ms: int | None = None
    trace_location: str | None = None
    category: str = ""
    dimensions: dict = field(default_factory=dict)  # DimensionCounts as a dict
    trajectory: dict = field(default_factory=dict)  # Trajectory as a dict, plus "ok"
