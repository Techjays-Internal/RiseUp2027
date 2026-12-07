from billing.agents_def import billing_agent, issue_credit, lookup_invoice, refund_agent, triage_agent
from billing.main import run


def test_tools():
    assert lookup_invoice("inv-1")["amount"] == 120.0
    assert issue_credit("c-9", 10.0) == "credited"


def test_handoffs_and_run():
    assert triage_agent.handoffs == [billing_agent, refund_agent]
    assert run("hi", "conv-1") == "triage:hi"
