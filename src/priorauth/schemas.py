"""Pydantic models for everything the model returns and everything the agent outputs.

"Never approve or deny" is part of the schema: Status has four values, none of which is a
coverage decision, and the model never fills it in (set_status does, in code).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Status = Literal["ready_to_submit", "needs_more_info", "route_to_clinician", "no_auth_required"]
CriterionStatus = Literal["met", "not_met", "not_applicable", "insufficient_evidence"]
CRITERION_IDS = ("C1", "C2", "C3", "C4", "C5")


class CriterionResult(BaseModel):
    id: Literal["C1", "C2", "C3", "C4", "C5"]
    status: CriterionStatus
    rationale: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class RedFlag(BaseModel):
    present: bool = False
    kind: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)


class EvaluationOutput(BaseModel):
    """What the `evaluate` node asks the model for."""
    criteria: list[CriterionResult]
    red_flag: RedFlag = Field(default_factory=RedFlag)
    summary: str

    @field_validator("criteria")
    @classmethod
    def one_per_criterion(cls, v: list[CriterionResult]) -> list[CriterionResult]:
        ids = sorted(c.id for c in v)
        if ids != list(CRITERION_IDS):
            raise ValueError(f"need exactly one result for each of {CRITERION_IDS}, got {ids}")
        return v


class MissingItem(BaseModel):
    code: str
    label: str
    criterion: str | None = None


class CitedRecord(BaseModel):
    id: str
    kind: str
    summary: str


class PacketCriterion(BaseModel):
    id: str
    title: str
    text: str
    status: CriterionStatus
    rationale: str
    evidence: list[CitedRecord] = Field(default_factory=list)
    guardrail_notes: list[str] = Field(default_factory=list)


class Packet(BaseModel):
    """Final agent output, shown to the clinician at the pause."""
    case_id: str
    run_id: str
    patient: dict
    insurer: str
    insurer_name: str
    order: dict
    auth_required: bool
    auth_reason: str
    status: Status
    status_reason: str
    criteria: list[PacketCriterion] = Field(default_factory=list)
    missing_items: list[MissingItem] = Field(default_factory=list)
    red_flag: RedFlag = Field(default_factory=RedFlag)
    summary: str = ""
    evidence_steps: int = 0
    evidence_incomplete: bool = False
    tool_failures: int = 0  # tool calls that still failed after retries (timeout, outage, malformed data)
    stop_reason: str = ""  # why evidence gathering ended: finished | loop_detected | step_limit | cost_cap | not_needed
    tools_called: list[str] = Field(default_factory=list)


class ClinicianDecision(BaseModel):
    decision: Literal["sign_off", "return_for_info", "decline_to_submit"]
    reviewer: str = "Ordering clinician"
    note: str = ""


# ---------------------------------------------------------------- raw loop (Tuesday spike)

class RawLoopAnswer(BaseModel):
    status: Status
    criteria: list[CriterionResult]
    missing_items: list[str] = Field(default_factory=list)
    summary: str

    @model_validator(mode="after")
    def all_criteria(self) -> "RawLoopAnswer":
        if sorted(c.id for c in self.criteria) != list(CRITERION_IDS):
            raise ValueError("need one result per criterion C1-C5")
        return self
