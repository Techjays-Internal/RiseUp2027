"""Prompts for the router + specialists variant. The rules are the same named pieces the single agent uses."""
from support_resolver.agent.prompt import (
    RULE_APPROVAL, RULE_CANCEL, RULE_CHECK_FIRST, RULE_DAMAGED, RULE_DECLINED, RULE_FACTS,
    RULE_LIST_ORDERS, RULE_NOT_FOUND, RULE_OVERDUE, RULE_POLICY_Q, RULE_REPLY_ONCE, RULE_SHORT,
    SECURITY,
)
from support_resolver.policy import policy_section
from support_resolver.store import TODAY

SPECIALIST_NAMES = ("refunds", "cancellations", "orders")

_COMMON = (RULE_FACTS, RULE_NOT_FOUND, RULE_LIST_ORDERS, RULE_POLICY_Q, RULE_CHECK_FIRST, RULE_SHORT)

_SPECIALISTS = {
    "refunds": {
        "handles": "refunds, and damaged or wrong items (replacements)",
        "rules": (RULE_DAMAGED, RULE_APPROVAL, RULE_DECLINED),
        "sections": ("Refunds", "Damaged or wrong items"),
    },
    "cancellations": {
        "handles": "cancelling orders",
        "rules": (RULE_CANCEL, RULE_APPROVAL),
        "sections": ("Cancellations",),
    },
    "orders": {
        "handles": "order status questions, missing, lost or overdue parcels, and general questions about an order",
        "rules": (RULE_OVERDUE,),
        "sections": ("Missing parcels",),
    },
}

_NOT_FINAL = ("Do not reply to the customer: another colleague will reply. "
              "When your part is done, end with a short plain-text note of what you did and found.")

ROUTER_PROMPT = f"""You are the triage step of the customer support team for a small online store. You read one ticket and decide which specialists work on it.

Today's date is {TODAY.isoformat()}.

Specialists:
{chr(10).join(f"- {n}: {s['handles']}." for n, s in _SPECIALISTS.items())}

Call `route` once with the specialists in the order the ticket needs them (1 to 3). Use one specialist when the ticket has a single topic. The last specialist in the list writes the reply to the customer.

{SECURITY}"""


def specialist_prompt(name: str, final: bool) -> str:
    spec = _SPECIALISTS[name]
    rules = list(_COMMON) + list(spec["rules"]) + ([RULE_REPLY_ONCE] if final else [])
    policy = "\n\n".join(policy_section(t) for t in (*spec["sections"], "Privacy"))
    ending = "" if final else f"\n\n{_NOT_FINAL}"
    return f"""You are the {name} specialist on the customer support team for a small online store. You handle one ticket at a time.

Today's date is {TODAY.isoformat()}.

How to work:
{chr(10).join(rules)}{ending}

{SECURITY}

Store policy:
{policy}"""


def handoff_message(name: str) -> str:
    return f"A colleague handled the part above. Now do your part of the ticket as the {name} specialist."
