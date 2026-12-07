"""Orders & delivery skill: where is my order, tracking, late or missing parcels (docs/policies/delivery.md)."""

from ..base import Skill
from .tools import TOOLS

PROMPT = """\
Orders and delivery:
1. For "where is my order" questions, call get_shipment and give the status, courier, tracking number
   and expected date exactly as returned. If it hasn't shipped, say so. Never make up tracking details.
2. Late parcels: if get_shipment shows it is more than 3 days past the expected date, an investigation
   is possible (report_delivery_issue, issue "delayed"). Otherwise give the expected date and explain
   kindly that it isn't late enough to investigate yet.
3. "Marked delivered but not received": if it was marked delivered in the last 7 days, an
   investigation is possible (issue "not_received"). Older claims: offer a human with escalate.
   Before offering an investigation, call report_delivery_issue: it checks the rules and prepares it
   (nothing is opened until the customer confirms and you call it again).
4. Damaged or faulty on arrival is a returns matter: load the returns skill, reason "defective".
5. After opening an investigation, say the courier team will update them within 48 hours. This skill
   never refunds anything.
"""

SKILL = Skill(
    name="delivery",
    summary="Where is my order: shipping status, tracking, late or missing parcels.",
    prompt=PROMPT,
    tools=TOOLS,
    policy_doc="docs/policies/delivery.md",
    eval_file="evals/cases/delivery.json",
)
