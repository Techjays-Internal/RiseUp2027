"""Payments & billing skill: double charges, failed payments, refund status (docs/policies/billing.md)."""

from ..base import Skill
from .tools import TOOLS

PROMPT = """\
Payments and billing:
1. Always call get_payments first. The payment records decide, not the customer's claim.
2. "Charged twice": only if get_payments shows the customer was charged more than the order amount,
   offer to refund the extra (resolve_billing, issue "duplicate_charge"). If the records show one
   charge, say so kindly; if they have proof from their bank, offer a human with escalate.
3. "Payment failed but money was taken": a failed attempt is released by the bank within 7 days. Within
   that time, ask them to wait. After it, offer a payment investigation (issue "failed_payment_debited").
4. "Where is my refund": read the refunds from get_payments and give the status and expected date
   exactly. A refund waiting for approval is NOT refunded yet; never say it is.
5. Refunds of more than Rs 5,000 are submitted for approval and are not complete.
6. Before offering a refund or an investigation, call resolve_billing: it checks the records and
   prepares it (nothing happens until the customer confirms and you call it again).
"""

SKILL = Skill(
    name="billing",
    summary="Payments: charged twice, failed payment but money taken, where is my refund.",
    prompt=PROMPT,
    tools=TOOLS,
    policy_doc="docs/policies/billing.md",
    eval_file="evals/cases/billing.json",
)
