"""Week 2 harness: schema checks, tool timeouts/retries, bad tool output, model retries, faults.
No model and no network: tools run against the synthetic database; the model is scripted."""

from __future__ import annotations

import json
from dataclasses import replace

import httpx
import openai
import pytest

from invoice_agent import faults, tools
from invoice_agent.resilience import call_with_retries

ARGS = json.dumps({"tax_id": "TX-84-5896129"})  # Tidewater Electrical (case-002)


def run(mode, name="lookup_vendor", args=ARGS, retries=2, timeout_s=0.3):
    log = []
    result, err = tools.call_tool(name, args, timeout_s=timeout_s, retries=retries,
                                  fault_set=((name, mode),), on_retry=lambda *a: log.append(a))
    return result, err, log


def test_schema_checks_types_and_enums_before_running():
    _, err = tools.call_tool("get_purchase_order", json.dumps({"po_number": 24003}))
    assert "po_number must be string, got number" in err
    problems = tools.schema_problems({"decision": "PAY", "lines": [{"sku": 1}]},
                                     tools._SCHEMA_BY_NAME["submit_decision"])
    assert any("decision must be one of" in p for p in problems)
    assert any("lines[0].sku must be string" in p for p in problems)
    assert any("lines[0].qty is missing" in p for p in problems)


def test_flaky_tool_is_retried_and_works():
    result, err, log = run("flaky")
    assert err is None and result["found"] and len(log) == 1


def test_dead_tool_gives_up_after_retries_with_advice():
    result, err, log = run("down")
    assert len(log) == 2 and "unavailable" in err and "tried 3 times" in err
    assert "SYSTEM_ERROR" in err and tools.is_system_fault(err)


def test_hanging_tool_times_out():
    _, err, log = run("timeout", retries=0, timeout_s=0.2)
    assert "timed out after 0.2 s" in err and tools.is_system_fault(err) and not log


def test_crashing_tool_is_not_retried():
    _, err, log = run("error")
    assert "internal error" in err and not log and tools.is_system_fault(err)


@pytest.mark.parametrize("name,args", [
    ("lookup_vendor", ARGS),
    ("get_purchase_order", json.dumps({"po_number": "PO-24003"})),
    ("read_invoice", json.dumps({"path": "data/invoices/case-002.pdf"})),
])
@pytest.mark.parametrize("mode", ["malformed", "empty"])
def test_bad_or_empty_output_is_not_passed_on_as_an_answer(name, args, mode):
    result, err, _ = run(mode, name, args)
    assert "returned unusable data" in err and tools.is_system_fault(err)
    assert set(result) == {"error"}  # an empty lookup must not read as "vendor not found"


def test_a_real_not_found_is_still_an_answer():
    result, err = tools.call_tool("lookup_vendor", json.dumps({"tax_id": "XX-00-0000000"}))
    assert err is None and result == {"found": False, "matches": []}


def test_fault_spec_parsing():
    assert faults.parse("lookup_vendor=down, read_invoice=empty") == (
        ("lookup_vendor", "down"), ("read_invoice", "empty"))
    with pytest.raises(ValueError):
        faults.parse("lookup_vendor=explode")


def _status_error(code):
    req = httpx.Request("POST", "http://x/v1/chat/completions")
    return openai.APIStatusError("boom", response=httpx.Response(code, request=req), body=None)


def test_model_call_retries_transient_errors_then_succeeds():
    calls, log = iter([_status_error(503), _status_error(429), "ok"]), []

    def call():
        v = next(calls)
        if isinstance(v, Exception):
            raise v
        return v

    assert call_with_retries(call, retries=2, base_s=1, on_retry=lambda *a: log.append(a),
                             sleep=lambda s: None) == "ok"
    assert [a[0] for a in log] == [1, 2]


def test_model_call_does_not_retry_a_bad_request():
    log = []

    def call():
        raise _status_error(400)

    with pytest.raises(openai.APIStatusError):
        call_with_retries(call, retries=3, base_s=1, on_retry=lambda *a: log.append(a), sleep=lambda s: None)
    assert log == []


def test_agent_holds_with_system_error_when_vendor_lookup_is_down(monkeypatch, cases, replay, settings):
    from conftest import decision_args
    from test_agent_loop import run_langgraph

    _, docs = replay
    case, doc = cases["case-002"], docs["case-002"]
    args = decision_args(doc, "HOLD", ["SYSTEM_ERROR"], None, None)
    script = [
        [("read_invoice", {"path": case["invoice"]})],
        [("lookup_vendor", {"tax_id": doc.vendor_tax_id, "invoice_number": doc.invoice_number})],
        [("submit_decision", args)],
    ]
    broken = replace(settings, faults=(("lookup_vendor", "down"),), tool_retries=1)
    monkeypatch.setattr("invoice_agent.tools.backoff_s", lambda *a: 0)
    trace = run_langgraph(monkeypatch, script, case["invoice"], broken)
    assert trace.status == "completed" and trace.decision["reason_codes"] == ["SYSTEM_ERROR"]
    assert trace.totals["retries"] == 1 and trace.faults == ["lookup_vendor=down"]


def test_system_error_is_refused_when_nothing_failed(monkeypatch, cases, replay, settings):
    from conftest import decision_args
    from test_agent_loop import run_langgraph

    _, docs = replay
    case, doc = cases["case-002"], docs["case-002"]
    script = [[("read_invoice", {"path": case["invoice"]})],
              [("submit_decision", decision_args(doc, "HOLD", ["SYSTEM_ERROR"], None, None))]]
    trace = run_langgraph(monkeypatch, script, case["invoice"], settings)
    refused = [s for s in trace.steps if s["type"] == "tool_call" and s["name"] == "submit_decision"]
    assert refused and "only for when a tool failed" in refused[0]["error"]
