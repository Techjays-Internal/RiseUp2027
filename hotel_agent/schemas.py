"""Tool argument schemas. Arguments are validated against these before any tool runs."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

IssueCode = Literal[
    "room_not_clean",
    "missing_amenities",
    "ac_not_working",
    "no_hot_water",
    "wifi_not_working",
    "noise_disturbance",
    "room_not_ready",
    "food_service",
    "wrong_charge",
    "refund_not_received",
    "safety_incident",
    "other",
]
TicketType = Literal["new", "follow_up", "overdue", "reopened", "repeat"]
Severity = Literal["P1", "P2", "P3"]
EscalateTo = Literal["none", "duty_manager", "general_manager"]


class GetGuestArgs(BaseModel):
    guest_ref: str = Field(description="Guest ID (e.g. G101) or room number (e.g. 304) exactly as given by the executive.")


class LookupIssuePolicyArgs(BaseModel):
    issue_code: IssueCode = Field(description="The single issue code that best matches the complaint.")


class LogTicketArgs(BaseModel):
    guest_id: str = Field(description="guest_id returned by get_guest, e.g. G101.")
    issue_code: IssueCode
    ticket_type: TicketType
    linked_ticket_id: Optional[str] = Field(default=None, description="Earlier ticket for the same issue. Required unless ticket_type is new.")
    severity: Severity
    escalate_to: EscalateTo
    guest_requested_manager: bool = Field(description="True only if the guest explicitly asks for a manager.")
    reply: str = Field(min_length=20, max_length=1200, description="Draft reply to the guest, 2-4 sentences.")
