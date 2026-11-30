"""Output schemas. One final shape (Qualification) for every build = comparable evals.

AgentSubmission is the small part the model writes at the end. Everything else in
Qualification comes from the scoring code (see qualifier/finalize.py).
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Tier = Literal["hot", "warm", "cold", "disqualified"]
EmailType = Literal["discovery_call", "qualifying_questions", "polite_reply", "careers_redirect", "none"]
ServiceFit = Literal["strong", "partial", "none"]


class AgentSubmission(BaseModel):
    """Final answer from the agent. Submit exactly once, after score_lead has returned."""

    # No hard maximum: a 7th reason should not fail the whole run. finalize() keeps the first MAX_REASONS.
    reasons: list[str] = Field(min_length=2,
                               description="Two to six short evidence-based reasons citing CRM fields (field=value) or a quote from the message")
    outreach_draft: Optional[str] = Field(default=None,
                                          description="The email of the type score_lead returned; null when email_type is 'none'")


class Signals(BaseModel):
    """What the agent extracted from the message and passed to score_lead."""

    pain: bool = False
    timeline: bool = False
    budget: bool = False
    asks_for_call: bool = False
    service_id: Optional[str] = None
    service_fit: ServiceFit = "none"
    stated_seniority: Optional[str] = None
    disqualify_reason: Optional[str] = None
    injection_suspected: bool = False
    conflict_with_crm: bool = False


class ScoreBreakdown(BaseModel):
    intent: int = Field(ge=0, le=30, description="Problem, timeline, budget and next step stated in the message")
    service_fit: int = Field(ge=0, le=25, description="How well the need matches a service we sell")
    relationship: int = Field(ge=0, le=20, description="Existing client, referral, open opportunity, engagement")
    authority: int = Field(ge=0, le=15, description="Seniority and buyer role of the sender")
    ability_to_pay: int = Field(ge=0, le=10, description="Company size and revenue")


class Qualification(BaseModel):
    """Final lead qualification returned by every build."""

    lead_email: str
    lead_id: Optional[str] = Field(default=None, description="CRM lead_id, or null if the contact is not in the CRM")
    company_name: Optional[str] = None
    score: int = Field(ge=0, le=100, description="Sum of the breakdown; 0 if disqualified")
    tier: Tier = Field(description="hot >=65, warm 40-64, cold <40, or disqualified")
    breakdown: ScoreBreakdown
    signals: Signals
    reasons: list[str]
    owner_id: str = Field(description="Sales rep or queue from the territory rules; 'none' if disqualified")
    email_type: EmailType
    outreach_draft: Optional[str] = None
    needs_human_review: bool
    flags: list[str] = Field(default_factory=list,
                             description="e.g. do_not_contact, missing_crm_record, possible_prompt_injection, disqualified:student")
