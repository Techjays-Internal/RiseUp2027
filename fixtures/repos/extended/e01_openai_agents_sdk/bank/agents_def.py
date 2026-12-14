"""Agent definitions: a triage agent with a handoff to the payments agent."""

from agents import Agent

from bank.tools import get_balance, transfer_funds


def build_triage() -> Agent:
    payments = Agent(
        name="Payments",
        instructions="You handle balance checks and transfers. Confirm amounts before moving money.",
        tools=[get_balance, transfer_funds],
    )
    return Agent(
        name="Triage",
        instructions="Answer general banking questions. Hand off anything about balances or transfers to Payments.",
        handoffs=[payments],
    )
