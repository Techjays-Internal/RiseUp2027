"""Support tools exposed to the model through a LangGraph ToolNode."""

from langchain_core.tools import tool

KB = {
    "refund": "Refunds are issued within 14 days of purchase.",
    "password": "Use the 'Forgot password' link on the sign-in page.",
    "invoice": "Invoices are emailed on the first of each month.",
}

ESCALATIONS: list[dict] = []


@tool
def search_kb(query: str) -> list[str]:
    """Search the knowledge base and return matching articles."""
    q = query.lower()
    return [text for title, text in KB.items() if q in title or q in text.lower()]


@tool
def escalate_ticket(summary: str, priority: str = "normal") -> str:
    """Escalate the conversation to a human agent."""
    ticket = {"id": len(ESCALATIONS) + 1, "summary": summary, "priority": priority}
    ESCALATIONS.append(ticket)
    return f"Escalated as ticket #{ticket['id']}"


TOOLS = [search_kb, escalate_ticket]
