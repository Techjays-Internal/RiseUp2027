"""The returns policy as code. The agent's tools call this; the model cannot override it.

Rule IDs match docs/policies/returns.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ... import policy_values
from ...tools.guards import APPROVAL_LIMIT, approval_limit, needs_approval  # noqa: F401  (APPROVAL_LIMIT: importers)

REASONS = ("changed_mind", "wrong_size", "defective", "not_delivered", "other")
ACTIONS = ("refund", "exchange")  # escalate is a shared tool, always allowed


@dataclass
class Decision:
    allowed: list[str]
    rule_ids: list[str]
    explanation: str
    refund_needs_approval: bool = False
    notes: list[str] = field(default_factory=list)
    windows: dict[str, int] = field(default_factory=dict)  # allowed action -> days after delivery it stays allowed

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
    # The windows live in support_agent/policy_values.toml ([returns]), read on every decision.
    unopened, opened_electronics, size_exchange, clothing_refund, cover = (
        policy_values.value("returns", k) for k in (
            "unopened_window_days", "opened_electronics_refund_days", "clothing_exchange_days",
            "clothing_refund_days", "defect_cover_days"))
    year = "1 year" if cover == 365 else f"{cover} days"

    if reason not in REASONS:
        return Decision([], ["R6"], f"Unknown reason '{reason}'. Use one of {', '.join(REASONS)}.")

    if reason in ("not_delivered", "other"):
        return Decision([], ["R6"], "Not covered by the returns rules: hand over to a human (escalate).")

    if reason == "defective":
        if days > cover:
            return Decision([], ["R4"], f"Delivered {days} days ago; the {year.replace(' ', '-')} defect cover "
                                        "has expired.")
        if in_stock:
            return Decision(["exchange"], ["R4"], f"Defective within {year} ({days} days): free replacement.",
                            windows={"exchange": cover})
        d = Decision(["refund"], ["R4"], f"Defective within {year} ({days} days) and out of stock: refund.",
                     windows={"refund": cover})
        return _approval(d, amount)

    # changed_mind / wrong_size
    if category == "clothing":
        allowed: list[str] = []
        why = []
        windows: dict[str, int] = {}
        if reason == "wrong_size" and days <= size_exchange:
            allowed.append("exchange")
            windows["exchange"] = size_exchange
            why.append(f"size exchange allowed within {size_exchange} days ({days} days)")
        if days <= clothing_refund:
            allowed.append("refund")
            windows["refund"] = clothing_refund
            why.append(f"clothing refund allowed within {clothing_refund} days ({days} days)")
        if not allowed:
            return Decision([], ["R3"], f"Clothing delivered {days} days ago: no refund after {clothing_refund} days"
                            + (f", size exchange only within {size_exchange} days." if reason == "wrong_size" else
                               "; exchanges are only for the wrong size."))
        return _approval(Decision(allowed, ["R3"], "; ".join(why).capitalize() + ".", windows=windows), amount)

    if not opened:
        if days <= unopened:
            return _approval(Decision(["refund", "exchange"], ["R2"],
                                      f"Unopened, delivered {days} days ago: refund or exchange within "
                                      f"{unopened} days.",
                                      windows={"refund": unopened, "exchange": unopened}), amount)
        return Decision([], ["R2"], f"Unopened but delivered {days} days ago: past the {unopened}-day window.")

    if category == "electronics":
        if days <= opened_electronics:
            return _approval(Decision(["refund"], ["R2"],
                                      f"Opened electronics, delivered {days} days ago: refund within "
                                      f"{opened_electronics} days.",
                                      windows={"refund": opened_electronics}), amount)
        return Decision([], ["R2"], f"Opened electronics delivered {days} days ago: past the "
                                    f"{opened_electronics}-day refund window. "
                                    "Only defects are covered (R4).")

    return Decision([], ["R2"], f"Opened {category} item: not returnable unless defective (R4).")


def _approval(d: Decision, amount: int) -> Decision:
    if "refund" in d.allowed and needs_approval(amount):  # R5 = platform rule P2
        d.refund_needs_approval = True
        d.rule_ids.append("R5")
        d.explanation += f" Refunds over Rs {approval_limit():,} need human approval (R5)."
    return d
