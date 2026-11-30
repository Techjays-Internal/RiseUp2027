"""Hotel complaint policy as plain code.

The LLM makes these decisions itself from the prompt. This module is the source of truth
that `log_ticket` checks the LLM's decision against, so a ticket that breaks the hotel's
rules can never be written to the log.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .store import fmt_time, parse_time

ESCALATING_TYPES = {"overdue", "reopened", "repeat"}
MANAGER_RESPONSE_MINUTES = 15


@dataclass
class Decision:
    ticket_type: str
    linked_ticket_id: str | None
    severity: str
    escalate_to: str
    action: str
    compensation: str
    due_by: str
    reasons: dict[str, str] = field(default_factory=dict)


def bump(severity: str) -> str:
    return {"P3": "P2", "P2": "P1", "P1": "P1"}[severity]


def base_severity(guest: dict) -> str:
    if guest["stay_status"] in ("in_house", "arriving") or guest["tier"] == "gold":
        return "P2"
    return "P3"


def classify_ticket_type(issue_code: str, stay_tickets: list[dict], now: datetime) -> tuple[str, dict | None, str]:
    """Is this complaint new, or a follow-up / overdue / reopened / repeat of an earlier one?"""
    if issue_code == "safety_incident":
        return "new", None, "safety incidents are always logged as a new ticket"
    same = [t for t in stay_tickets if t["issue_code"] == issue_code]
    if not same:
        return "new", None, "no earlier ticket for this issue in this stay"
    latest = same[-1]
    reports = sum(t["reports"] for t in same)
    due = parse_time(latest["due_by"])
    if latest["status"] == "open" and now <= due:
        return "follow_up", latest, f"{latest['ticket_id']} is open and not yet due (due {latest['due_by']})"
    if reports + 1 >= 3:
        return "repeat", latest, f"this is report #{reports + 1} of this issue in this stay"
    if latest["status"] == "open":
        return "overdue", latest, f"{latest['ticket_id']} is still open and was due {latest['due_by']}"
    return "reopened", latest, f"{latest['ticket_id']} was resolved but the problem is back"


def decide(guest: dict, stay_tickets: list[dict], issue: dict, guest_requested_manager: bool, now: datetime) -> Decision:
    code = issue["issue_code"]
    ticket_type, latest, type_reason = classify_ticket_type(code, stay_tickets, now)
    reasons = {"ticket_type": type_reason}

    # Severity
    if code == "safety_incident":
        severity, reasons["severity"] = "P1", "safety incident"
    elif ticket_type == "follow_up":
        severity, reasons["severity"] = latest["severity"], f"follow-up keeps the severity of {latest['ticket_id']}"
    else:
        base = base_severity(guest)
        why = f"{guest['stay_status']} {guest['tier']} guest -> {base}"
        if ticket_type in ESCALATING_TYPES:
            severity, why = bump(base), why + f", raised one level for a {ticket_type} complaint"
        else:
            severity = base
        reasons["severity"] = why

    # Escalation
    if code == "safety_incident":
        escalate_to, reasons["escalate_to"] = "general_manager", "safety incidents go to the General Manager"
    elif code == "other":
        escalate_to, reasons["escalate_to"] = "duty_manager", "no standard fix for this issue"
    elif ticket_type in ESCALATING_TYPES:
        escalate_to, reasons["escalate_to"] = "duty_manager", f"{ticket_type} complaints go to the Duty Manager"
    elif guest_requested_manager:
        escalate_to, reasons["escalate_to"] = "duty_manager", "the guest asked for a manager"
    else:
        escalate_to, reasons["escalate_to"] = "none", "standard fix, handled by the department"

    # Action, compensation, deadline
    if ticket_type == "follow_up":
        action = f"Chase {issue['department']} on {latest['ticket_id']} and share the ETA with the guest"
        compensation = latest["compensation"]
        due_by = latest["due_by"]
    elif ticket_type in ESCALATING_TYPES:
        action = f"{issue['standard_fix']}; Duty Manager to call the guest within {MANAGER_RESPONSE_MINUTES} min"
        compensation = "Duty Manager to decide" if ticket_type == "repeat" else issue["escalated_offer"]
        due_by = fmt_time(now + timedelta(minutes=MANAGER_RESPONSE_MINUTES))
    else:
        action = issue["standard_fix"]
        if escalate_to == "duty_manager" and code != "other":
            action += f"; Duty Manager to call the guest within {MANAGER_RESPONSE_MINUTES} min"
        compensation = issue["compensation"]
        due_by = fmt_time(now + timedelta(minutes=issue["fix_minutes"]))

    return Decision(
        ticket_type=ticket_type,
        linked_ticket_id=latest["ticket_id"] if latest else None,
        severity=severity,
        escalate_to=escalate_to,
        action=action,
        compensation=compensation,
        due_by=due_by,
        reasons=reasons,
    )
