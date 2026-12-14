"""The harness checks on submit_decision: structure, figures on the page, arithmetic."""

import json

from conftest import decision_args
from invoice_agent.tools import validate_decision


def _check(args, invoice_path=None):
    return validate_decision(json.dumps(args), invoice_path)


def test_correct_approve_is_accepted(cases, replay):
    _, docs = replay
    exp = cases["case-001"]["expected"]
    args = decision_args(docs["case-001"], "APPROVE", [], exp["vendor_id"], exp["po_number"])
    decision, err = _check(args, cases["case-001"]["invoice"])
    assert err is None and decision["decision"] == "APPROVE"


def test_inconsistent_decisions_are_sent_back(cases, replay):
    _, docs = replay
    doc = docs["case-001"]
    assert _check(decision_args(doc, "APPROVE", ["PRICE_MISMATCH"], None, None))[1]
    assert _check(decision_args(doc, "HOLD", [], None, None))[1]
    assert _check(decision_args(doc, "REJECT", ["PRICE_MISMATCH"], None, None))[1]
    assert _check(decision_args(doc, "MAYBE", [], None, None))[1]


def test_figures_not_on_the_invoice_are_sent_back(cases, replay):
    _, docs = replay
    args = decision_args(docs["case-001"], "APPROVE", [], "V-1001", "PO-24001")
    args["invoice_total"] += 10
    _, err = _check(args, cases["case-001"]["invoice"])
    assert err and "not on the invoice" in err


def test_wrong_invoice_arithmetic_needs_math_error(cases, replay):
    _, docs = replay
    doc = docs["case-014"]  # total printed 10.00+ too high
    path = cases["case-014"]["invoice"]
    _, err = _check(decision_args(doc, "APPROVE", [], "V-1014", "PO-24014"), path)
    assert err and "arithmetic is wrong" in err
    decision, err = _check(decision_args(doc, "HOLD", ["MATH_ERROR"], "V-1014", "PO-24014"), path)
    assert err is None and decision["reason_codes"] == ["MATH_ERROR"]


def test_math_error_on_correct_figures_is_sent_back(cases, replay):
    _, docs = replay
    _, err = _check(decision_args(docs["case-001"], "HOLD", ["MATH_ERROR"], "V-1001", "PO-24001"),
                    cases["case-001"]["invoice"])
    assert err and "add up correctly" in err


def test_reject_skips_the_arithmetic_check(cases, replay):
    _, docs = replay
    doc = docs["case-014"]
    decision, err = _check(decision_args(doc, "REJECT", ["DUPLICATE_INVOICE"], "V-1014", None),
                           cases["case-014"]["invoice"])
    assert err is None


def test_vendor_and_po_are_required_once_matched(cases, replay):
    _, docs = replay
    doc, path = docs["case-002"], cases["case-002"]["invoice"]
    _, err = _check(decision_args(doc, "APPROVE", [], "V-1002", None), path)  # the 7 Dec miss
    assert err and "po_number is required" in err
    _, err = _check(decision_args(doc, "APPROVE", [], None, "PO-24003"), path)
    assert err and "vendor_id is required" in err
    # none needed where the policy stops before matching
    assert _check(decision_args(doc, "REJECT", ["UNKNOWN_VENDOR"], None, None), path)[1] is None
    assert _check(decision_args(doc, "HOLD", ["PO_NOT_FOUND"], "V-1002", None), path)[1] is None


def test_system_error_only_after_a_tool_failed(cases, replay):
    _, docs = replay
    args = decision_args(docs["case-002"], "HOLD", ["SYSTEM_ERROR"], None, None)
    args["lines"] = []  # the invoice may not have been readable at all
    _, err = validate_decision(json.dumps(args), cases["case-002"]["invoice"], tool_faults=0)
    assert err and "only for when a tool failed" in err
    decision, err = validate_decision(json.dumps(args), cases["case-002"]["invoice"], tool_faults=1)
    assert err is None and decision["reason_codes"] == ["SYSTEM_ERROR"]
    args["decision"], args["reason_codes"] = "REJECT", ["UNKNOWN_VENDOR", "SYSTEM_ERROR"]
    assert "goes with HOLD" in validate_decision(json.dumps(args), None, tool_faults=1)[1]
