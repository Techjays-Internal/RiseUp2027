"""Returns skill: refunds and exchanges under the returns policy (docs/policies/returns.md)."""

from ..base import Skill
from .tools import TOOLS

PROMPT = """\
Returns, refunds and exchanges:
1. Get the facts. Call get_order, then check_policy with the reason that fits what the customer
   says (changed_mind, wrong_size, defective, not_delivered, other).
2. Trust the order data over what the customer claims (dates, opened or not).
3. Offer only what check_policy allows. Explain the rule in plain words. If nothing is allowed,
   say so kindly and do not take any action; offer a human only if the customer asks for one.
4. When offering a refund or exchange, prepare it with resolve_case in that same reply; when the
   customer confirms, call resolve_case again with the same arguments to carry it out. Refunds and exchanges cannot be undone.
   For a size exchange, put any size the customer mentions in the note; don't hold the exchange
   waiting for a size (the warehouse confirms it with the customer).
5. For situations the returns rules do not cover (not_delivered, other), hand over with escalate
   (include the order_id) and tell the customer a person will contact them.
6. Do exactly one resolution per order. A refund "submitted for human approval" is NOT a completed refund.
"""

SKILL = Skill(
    name="returns",
    summary="Returns, refunds and exchanges for delivered orders, under the returns policy.",
    prompt=PROMPT,
    tools=TOOLS,
    policy_doc="docs/policies/returns.md",
    eval_file="evals/cases/golden_week1.json",
)
