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
    args = decision_args(docs["case-001"], "APPROVE", [], None, None)
    args["invoice_total"] += 10
    _, err = _check(args, cases["case-001"]["invoice"])
    assert err and "not on the invoice" in err


def test_wrong_invoice_arithmetic_needs_math_error(cases, replay):
    _, docs = replay
    doc = docs["case-014"]  # total printed 10.00+ too high
    path = cases["case-014"]["invoice"]
    _, err = _check(decision_args(doc, "APPROVE", [], None, None), path)
    assert err and "arithmetic is wrong" in err
    decision, err = _check(decision_args(doc, "HOLD", ["MATH_ERROR"], None, None), path)
    assert err is None and decision["reason_codes"] == ["MATH_ERROR"]


def test_math_error_on_correct_figures_is_sent_back(cases, replay):
    _, docs = replay
    _, err = _check(decision_args(docs["case-001"], "HOLD", ["MATH_ERROR"], None, None),
                    cases["case-001"]["invoice"])
    assert err and "add up correctly" in err


def test_reject_skips_the_arithmetic_check(cases, replay):
    _, docs = replay
    doc = docs["case-014"]
    decision, err = _check(decision_args(doc, "REJECT", ["DUPLICATE_INVOICE"], None, None),
                           cases["case-014"]["invoice"])
    assert err is None
