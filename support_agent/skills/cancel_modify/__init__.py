"""Cancel / modify skill: cancel an order or change its address before it ships (docs/policies/cancel_modify.md)."""

from ..base import Skill
from .tools import TOOLS

PROMPT = """\
Cancelling or changing an order:
1. Call get_order first and look at its status. Orders can be cancelled, or have their delivery
   address changed, only while they are "placed" or "packed" (not shipped yet).
2. Shipped orders can't be cancelled or redirected: say so, give the delivery status if useful, and
   explain a return is possible after delivery. Delivered orders: that's a return (returns skill).
3. Before cancelling, tell the customer what happens to their money: prepaid orders are refunded to
   the original payment method; cash on delivery has nothing to refund; refunds over Rs 5,000 are
   submitted for approval and are NOT complete.
4. For an address change, get the full new address including the 6-digit PIN code and read it back
   before confirming.
5. Before offering to cancel or change the address, call cancel_order or change_address: it checks
   the rules and prepares it (nothing happens until the customer confirms and you call it again).
"""

SKILL = Skill(
    name="cancel_modify",
    summary="Cancel an order, or change its delivery address, before it ships.",
    prompt=PROMPT,
    tools=TOOLS,
    policy_doc="docs/policies/cancel_modify.md",
    eval_file="evals/cases/cancel_modify.json",
)
