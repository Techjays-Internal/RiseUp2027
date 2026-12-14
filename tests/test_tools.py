"""Tools against the committed synthetic AP database and invoices."""

import json

import pytest

from invoice_agent import tools


def test_read_invoice_returns_text(cases):
    out = tools.read_invoice(cases["case-001"]["invoice"])
    assert cases["case-001"]["expected"]["invoice_number"] in out["text"]


def test_read_invoice_refuses_paths_outside_the_invoice_folder():
    with pytest.raises(tools.ToolError):
        tools.read_invoice("pyproject.toml")
    with pytest.raises(tools.ToolError):
        tools.read_invoice("data/invoices/../ap.db")


def test_lookup_vendor_by_tax_id_finds_the_labelled_vendor(cases, replay):
    _, docs = replay
    for case_id in ("case-001", "case-002", "case-008"):  # 008: name variant, tax ID still matches
        out = tools.lookup_vendor(tax_id=docs[case_id].vendor_tax_id, name=docs[case_id].vendor_name)
        assert out["found"]
        assert out["matches"][0]["vendor_id"] == cases[case_id]["expected"]["vendor_id"]


def test_lookup_vendor_reports_unknown_and_blocked(replay):
    _, docs = replay
    unknown = tools.lookup_vendor(tax_id=docs["case-005"].vendor_tax_id, name=docs["case-005"].vendor_name)
    assert unknown == {"found": False, "matches": []}
    blocked = tools.lookup_vendor(tax_id=docs["case-013"].vendor_tax_id)
    assert blocked["matches"][0]["status"] == "blocked"


def test_lookup_vendor_flags_duplicates_only_for_the_paid_invoice(replay):
    _, docs = replay
    dup = docs["case-004"]
    out = tools.lookup_vendor(tax_id=dup.vendor_tax_id, invoice_number=dup.invoice_number)
    assert out["matches"][0]["duplicate_invoices"]
    clean = docs["case-001"]
    out = tools.lookup_vendor(tax_id=clean.vendor_tax_id, invoice_number=clean.invoice_number)
    assert out["matches"][0]["duplicate_invoices"] == []


def test_get_purchase_order_includes_received_quantities(cases):
    po_number = cases["case-009"]["expected"]["po_number"]  # partial receipt, over-billed
    po = tools.get_purchase_order(po_number)
    assert po["found"] and po["status"] == "open"
    assert any(l["qty_received"] < l["qty_ordered"] for l in po["lines"])
    assert tools.get_purchase_order("PO-00000") == {"found": False, "po_number": "PO-00000"}


def test_call_tool_turns_bad_input_into_errors_the_model_can_read():
    result, err = tools.call_tool("get_purchase_order", "{not json")
    assert err and "not valid JSON" in result["error"]
    result, err = tools.call_tool("get_purchase_order", json.dumps({"po": "PO-1"}))
    assert err and "po_number is missing" in result["error"] and "po is not a known argument" in err
    result, err = tools.call_tool("delete_everything", "{}")
    assert err and "unknown tool" in result["error"]
