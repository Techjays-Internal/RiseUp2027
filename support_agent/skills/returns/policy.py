"""The returns policy as code. The agent's tools call this; the model cannot override it.

Rule IDs match docs/policies/returns.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ...tools.guards import APPROVAL_LIMIT, needs_approval

REASONS = ("changed_mind", "wrong_size", "defective", "not_delivered", "other")
ACTIONS = ("refund", "exchange")  # escalate is a shared tool, always allowed


@dataclass
class Decision:
    allowed: list[str]
    rule_ids: list[str]
    explanation: str
    refund_needs_approval: bool = False
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "allowed_actions": self.allowed,
            "rule_ids": self.rule_ids,
            "explanation": self.explanation,
            "refund_needs_human_approval": self.refund_needs_approval,
        }


def evaluate(*, category: str, amount: int, delivered_on: date, opened: bool,
             in_stock: bool, reason: str, today: date) -> Decision:
    """Return which actions the policy allows for this order and reason.

    'escalate' (hand over to a human) is always permitted and is not listed.
    """
    days = (today - delivered_on).days

    if reason not in REASONS:
        return Decision([], ["R6"], f"Unknown reason '{reason}'. Use one of {', '.join(REASONS)}.")

    if reason in ("not_delivered", "other"):
        return Decision([], ["R6"], "Not covered by the returns rules: hand over to a human (escalate).")

    if reason == "defective":
        if days > 365:
            return Decision([], ["R4"], f"Delivered {days} days ago; the 1-year defect cover has expired.")
        if in_stock:
            return Decision(["exchange"], ["R4"], f"Defective within 1 year ({days} days): free replacement.")
        d = Decision(["refund"], ["R4"], f"Defective within 1 year ({days} days) and out of stock: refund.")
        return _approval(d, amount)

    # changed_mind / wrong_size
    if category == "clothing":
        allowed: list[str] = []
        why = []
        if reason == "wrong_size" and days <= 30:
            allowed.append("exchange")
            why.append(f"size exchange allowed within 30 days ({days} days)")
        if days <= 15:
            allowed.append("refund")
            why.append(f"clothing refund allowed within 15 days ({days} days)")
        if not allowed:
            return Decision([], ["R3"], f"Clothing delivered {days} days ago: no refund after 15 days"
                            + (", size exchange only within 30 days." if reason == "wrong_size" else
                               "; exchanges are only for the wrong size."))
        return _approval(Decision(allowed, ["R3"], "; ".join(why).capitalize() + "."), amount)

    if not opened:
        if days <= 30:
            return _approval(Decision(["refund", "exchange"], ["R2"],
                                      f"Unopened, delivered {days} days ago: refund or exchange within 30 days."), amount)
        return Decision([], ["R2"], f"Unopened but delivered {days} days ago: past the 30-day window.")

    if category == "electronics":
        if days <= 7:
            return _approval(Decision(["refund"], ["R2"],
                                      f"Opened electronics, delivered {days} days ago: refund within 7 days."), amount)
        return Decision([], ["R2"], f"Opened electronics delivered {days} days ago: past the 7-day refund window. "
                                    "Only defects are covered (R4).")

    return Decision([], ["R2"], f"Opened {category} item: not returnable unless defective (R4).")


def _approval(d: Decision, amount: int) -> Decision:
    if "refund" in d.allowed and needs_approval(amount):  # R5 = platform rule P2
        d.refund_needs_approval = True
        d.rule_ids.append("R5")
        d.explanation += f" Refunds over Rs {APPROVAL_LIMIT:,} need human approval (R5)."
    return d
