"""Failure categories from trace signals (no model, no files)."""

from invoice_agent.failures import signals


def trace(steps, status="completed"):
    return {"status": status, "error": None, "steps": steps}


def model(step, calls=(), error=None):
    return {"step": step, "type": "model_call", "tool_calls": list(calls), "error": error}


def tool(step, name, args, error=None):
    return {"step": step, "type": "tool_call", "name": name, "arguments": args, "error": error}


def cats(t):
    return sorted({c for c, _ in signals(t)})


def test_clean_run_has_no_signals():
    t = trace([model(1, [{"name": "read_invoice"}]), tool(1, "read_invoice", '{"path": "a"}')])
    assert signals(t) == []


def test_each_category_is_detected():
    assert cats(trace([tool(1, "fetch_po", "{}", "unknown tool 'fetch_po'; available: ...")])) == ["wrong_tool"]
    assert cats(trace([tool(1, "lookup_vendor", "{}", "missing arguments [], unknown arguments ['vat']")])) == ["bad_arguments"]
    assert cats(trace([model(1, [])])) == ["gave_up_early"]
    assert cats(trace([tool(1, "lookup_vendor", '{"tax_id": "X"}'),
                       tool(2, "lookup_vendor", '{ "tax_id":"X" }')])) == ["looped"]
    assert cats(trace([tool(3, "submit_decision", "{}",
                            "the invoice's own arithmetic is wrong: ...")])) == ["hallucinated"]
    assert cats(trace([tool(3, "submit_decision", "{}",
                            "these figures are not on the invoice: X")])) == ["hallucinated"]
    assert cats(trace([tool(3, "submit_decision", "{}", "APPROVE must have no reason codes")])) == ["bad_arguments"]
    assert cats(trace([model(1, error="timeout")], status="error")) == ["infra_error"]


def test_step_limit_without_repeats_is_giving_up():
    assert cats(trace([model(1, [])] * 2, status="max_steps_exceeded")) == ["gave_up_early"]


def test_a_normal_lookup_miss_is_not_a_failure():
    assert signals(trace([tool(2, "get_purchase_order", '{"po_number": "PO-9"}', "no purchase order PO-9")])) == []
