"""Output schema for a Sherlog investigation. One report per time period."""
from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class Verdict(str, Enum):
    attack = "attack"
    benign = "benign"
    unclear = "unclear"


class Period(BaseModel):
    start: datetime
    end: datetime


class Campaign(BaseModel):
    source_ips: list[str]
    target_paths: list[str]
    first_seen: datetime
    last_seen: datetime
    request_count: int = Field(ge=0)
    technique: str = Field(description="CAPEC/OWASP category, e.g. 'CAPEC-66 SQL Injection'")
    evidence: list[str] = Field(
        default_factory=list, description="Request IDs backing this campaign"
    )


class ActionType(str, Enum):
    block_ip = "block_ip"
    waf_rule = "waf_rule"


class RecommendedAction(BaseModel):
    type: ActionType
    target: str
    ttl_hours: int = Field(ge=1, le=24)
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = ""


class ReportBody(BaseModel):
    """What the model submits (via the submit_report tool). The engine adds period/incomplete."""

    verdict: Verdict
    attack_types: list[str] = Field(
        default_factory=list, description="CAPEC/OWASP categories, e.g. 'CAPEC-66 SQL Injection'"
    )
    campaigns: list[Campaign] = Field(default_factory=list)
    evidence: list[str] = Field(
        default_factory=list, description="All cited request IDs; each must exist in the window"
    )
    recommended_actions: list[RecommendedAction] = Field(default_factory=list)
    summary: str = Field(description="Plain-language answer for an on-call engineer")


class InvestigationReport(ReportBody):
    period: Period
    incomplete: bool = Field(default=False, description="True if stopped by a step/cost cap")
