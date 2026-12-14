"""Tools the support agent can call."""

from langchain_core.tools import tool

from support.db import ORDERS, REFUNDS, TICKETS


@tool
def search_orders(customer_id: str) -> list[dict]:
    """Look up a customer's past orders by customer ID."""
    return [o for o in ORDERS if o["customer_id"] == customer_id]


@tool
def read_ticket(ticket_id: str) -> str:
    """Read the text of a support ticket."""
    return TICKETS.get(ticket_id, "")


@tool
def issue_refund(order_id: str, amount: float) -> dict:
    """Issue a refund for an order."""
    refund = {"order_id": order_id, "amount": amount, "status": "issued"}
    REFUNDS.append(refund)
    return refund


TOOLS = [search_orders, read_ticket, issue_refund]
