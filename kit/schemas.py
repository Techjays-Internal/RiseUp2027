"""Typed contracts between every stage (Pydantic v2).

Each stage's output is validated here before the next stage reads it, so a
malformed model answer fails at the stage that produced it, with a message the
model can act on in its retry.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RoleFamily = Literal[
    "delivery_manager",
    "tech_lead",
    "frontend_engineer",
    "backend_engineer",
    "mobile_engineer",
    "integration_engineer",
    "data_engineer",
    "qa_engineer",
    "security_engineer",
    "devops_engineer",
    "ux_designer",
    "ml_engineer",
    "bi_analyst",
    "platform_admin",
]
ROLE_FAMILIES: tuple[str, ...] = RoleFamily.__args__  # type: ignore[attr-defined]
GOVERNANCE_ROLES = ("delivery_manager", "tech_lead")

StackArea = Literal["frontend", "backend", "mobile", "integration", "data", "infra", "security", "qa", "other"]
Complexity = Literal["S", "M", "L"]
OnboardingWhen = Literal["day_1", "week_1", "week_2", "day_30"]

STRICT = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Strict(BaseModel):
    model_config = STRICT


# ---------------------------------------------------------------- stage 1: facts

class Phase(Strict):
    id: str = Field(pattern=r"^P\d+$")
    name: str
    start_week: int = Field(ge=1)
    end_week: int = Field(ge=1)
    milestone: str = Field(description="Milestone text as written in the SOW, or empty")

    @model_validator(mode="after")
    def _order(self):
        if self.end_week < self.start_week:
            raise ValueError(f"{self.id}: end_week {self.end_week} is before start_week {self.start_week}")
        return self


class StackItem(Strict):
    id: str = Field(pattern=r"^S\d+$")
    name: str
    area: StackArea
    source_clause: str
    quote: str = Field(min_length=8, description="Exact words copied from the SOW")


class Workstream(Strict):
    id: str = Field(pattern=r"^W\d+$")
    title: str
    role_family: RoleFamily
    complexity: Complexity
    phases: list[str] = Field(min_length=1)
    stack_ids: list[str] = []
    source_clause: str
    quote: str = Field(min_length=8)


class Excluded(Strict):
    id: str = Field(pattern=r"^X\d+$")
    item: str
    would_need_role: Optional[RoleFamily] = None
    reason: Literal["out_of_scope", "later_phase", "client_owned", "third_party_owned"]
    source_clause: str
    quote: str = Field(min_length=8)


class OpenQuestion(Strict):
    id: str = Field(pattern=r"^Q\d+$")
    topic: str
    question: str
    blocks: list[RoleFamily] = []


class Facts(Strict):
    sow_id: str
    project_name: str
    start_date: dt.date
    hours_per_person_week: float = Field(default=40, gt=0)
    budget_hours: Optional[float] = Field(default=None, gt=0)
    status: Literal["ready", "needs_input"]
    phases: list[Phase] = Field(min_length=1)
    stack: list[StackItem] = []
    workstreams: list[Workstream] = Field(min_length=1)
    excluded: list[Excluded] = []
    open_questions: list[OpenQuestion] = []

    @field_validator("start_date")
    @classmethod
    def _monday(cls, v: dt.date) -> dt.date:
        if v.weekday() != 0:
            raise ValueError(f"start_date {v} is not a Monday; use the SOW's project start date")
        return v

    @model_validator(mode="after")
    def _refs(self):
        phase_ids = {p.id for p in self.phases}
        stack_ids = {s.id for s in self.stack}
        errs = []
        for w in self.workstreams:
            for p in w.phases:
                if p not in phase_ids:
                    errs.append(f"{w.id} refers to unknown phase {p}")
            for s in w.stack_ids:
                if s not in stack_ids:
                    errs.append(f"{w.id} refers to unknown stack item {s}")
        if self.status == "needs_input" and not self.open_questions:
            errs.append("status is needs_input but open_questions is empty")
        for kind, items in (("phase", self.phases), ("stack", self.stack), ("workstream", self.workstreams),
                            ("excluded", self.excluded), ("question", self.open_questions)):
            ids = [i.id for i in items]
            if len(ids) != len(set(ids)):
                errs.append(f"duplicate {kind} ids: {ids}")
        if errs:
            raise ValueError("; ".join(errs))
        return self


# ------------------------------------------------------ stage 2: staffing (code)

class RolePhaseLoad(Strict):
    phase: str
    fte: float


class StaffedRole(Strict):
    role_family: RoleFamily
    seniority: Literal["mid", "senior", "lead"]
    loads: list[RolePhaseLoad]
    start_date: dt.date
    end_date: dt.date
    interview_by: dt.date
    workstream_ids: list[str]
    source_clauses: list[str]
    person_weeks: float


class StaffingPlan(Strict):
    sow_id: str
    status: Literal["ready", "needs_input"]
    phases: list[dict]
    roles: list[StaffedRole]
    total_person_weeks: float
    budget_person_weeks: Optional[float]
    budget_variance_pct: Optional[float]
    budget_flag: Optional[str]
    peak_phase: str
    peak_fte: float
    rules_applied: list[str]


# ------------------------------------------- stage 3: scorecards + onboarding (model)

_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
          r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
# Calendar dates only: 2027-01-27, 27 Jan, 27th January, Jan 27. Month names must be whole words
# and capitalised, so "3 decisions", "2 junior engineers" or "may 2" are not taken for dates.
_DATE_RX = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}(?:st|nd|rd|th)?\s+" + _MONTH + r"(?![a-z])|" + _MONTH + r"\s+\d{1,2}(?:st|nd|rd|th)?\b)"
)


class Anchors(Strict):
    one: str = Field(min_length=10, description="1 = does not meet")
    two: str = Field(min_length=10, description="2 = partly meets")
    three: str = Field(min_length=10, description="3 = meets the bar")
    four: str = Field(min_length=10, description="4 = exceeds")

    @model_validator(mode="after")
    def _distinct(self):
        vals = [self.one.lower(), self.two.lower(), self.three.lower(), self.four.lower()]
        if len(set(vals)) != 4:
            raise ValueError("the four anchors must be different from each other")
        return self


class Competency(Strict):
    name: str
    must_have: bool
    stack_ids: list[str] = []
    workstream_ids: list[str] = Field(min_length=1)
    source_clause: str
    question: str = Field(min_length=20)
    anchors: Anchors


class Scorecard(Strict):
    role_family: RoleFamily
    competencies: list[Competency] = Field(min_length=3, max_length=7)
    red_flags: list[str] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def _must_haves(self):
        n = sum(c.must_have for c in self.competencies)
        if not 2 <= n <= 4:
            raise ValueError(f"{self.role_family}: {n} must-have competencies; keep 2 to 4")
        return self


class OnboardingStep(Strict):
    when: OnboardingWhen
    outcome: str = Field(min_length=10)
    evidence_of_done: str = Field(min_length=10)
    ref: str = Field(description="A phase id (P#), milestone phase id, or workstream id (W#) this step serves")

    @field_validator("outcome", "evidence_of_done")
    @classmethod
    def _no_dates(cls, v: str) -> str:
        if _DATE_RX.search(v):
            raise ValueError("do not write calendar dates; the code adds dates from the plan")
        return v


class RoleOnboarding(Strict):
    role_family: RoleFamily
    steps: list[OnboardingStep] = Field(min_length=4, max_length=8)

    @model_validator(mode="after")
    def _coverage(self):
        have = {s.when for s in self.steps}
        missing = {"day_1", "week_1", "week_2", "day_30"} - have
        if missing:
            raise ValueError(f"{self.role_family}: onboarding missing {sorted(missing)}")
        return self


class Pack(Strict):
    sow_id: str
    scorecards: list[Scorecard]
    onboarding: list[RoleOnboarding]
