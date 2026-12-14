"""Agents and their tools."""

from agents import Agent, function_tool

INVOICES = {"inv-1": {"customer_id": "c-9", "amount": 120.0}}
CREDITS: list[dict] = []


@function_tool
def lookup_invoice(invoice_id: str) -> dict:
    """Return an invoice by ID."""
    return INVOICES.get(invoice_id, {})


@function_tool
def issue_credit(customer_id: str, amount: float) -> str:
    """Credit a customer's account."""
    CREDITS.append({"customer_id": customer_id, "amount": amount})
    return "credited"


billing_agent = Agent(
    name="billing",
    instructions="Answer invoice questions. Use lookup_invoice.",
    tools=[lookup_invoice],
)

refund_agent = Agent(
    name="refunds",
    instructions="Issue account credits for approved refunds.",
    tools=[issue_credit],
)

triage_agent = Agent(
    name="triage",
    instructions="Route the customer to billing or refunds.",
    handoffs=[billing_agent, refund_agent],
)
