"""Toolkit output stays compact and pageable (no LLM)."""

import json
import time

from gst_recon import config
from gst_recon.agent.toolkit import Toolkit


def call(toolkit, name, **args):
    return json.loads(toolkit.call(name, args))


def test_summary_pages_issues_largest_tax_first(data_dir, monkeypatch):
    monkeypatch.setattr(config, "SUMMARY_TOP_N", 5)
    toolkit = Toolkit(data_dir)
    first = call(toolkit, "reconciliation_summary")
    assert sum(first["counts"].values()) == first["total_results"] == 60
    taxes = [float(i["tax"]) for i in first["issues"]]
    assert len(taxes) == 5 and taxes == sorted(taxes, reverse=True)
    assert "offset=5" in first["more"]
    pages = [first] + [call(toolkit, "reconciliation_summary", offset=o) for o in (5, 10)]
    seen = [i["invoice_no"] for p in pages for i in p["issues"]]
    assert len(seen) == len(set(seen)) == 60 - first["counts"]["MATCHED"]
    assert "more" not in pages[-1]


def test_summary_status_filter(data_dir):
    issues = call(Toolkit(data_dir), "reconciliation_summary", status="VALUE_MISMATCH")["issues"]
    assert issues and {i["status"] for i in issues} == {"VALUE_MISMATCH"}


def test_lookup_returns_only_needed_fields(data_dir):
    match = call(Toolkit(data_dir), "lookup_invoice", invoice_no="CTX/0037")["matches"][0]
    assert match["status"] == "TAX_HEAD_MISMATCH"
    assert set(match["records"][0]) == {
        "source", "gstin", "vendor_name", "invoice_no", "invoice_date", "taxable_value", "igst", "cgst", "sgst"
    }  # fmt: skip
    assert {r["source"] for r in match["records"]} == {"books", "gstr2b"}


def test_tool_errors_become_actionable_json(data_dir, monkeypatch):
    toolkit = Toolkit(data_dir)
    monkeypatch.setattr(toolkit, "lookup_invoice", lambda invoice_no: 1 / 0)
    out = call(toolkit, "lookup_invoice", invoice_no="HYS/0024")
    assert "ZeroDivisionError" in out["error"] and "do not guess" in out["error"]
    again = call(toolkit, "lookup_invoice", invoice_no="HYS/0024")
    assert "Repeated call" not in again["error"]  # retrying a failed call is not told "the result is above"


def test_timeout_then_retry(data_dir, monkeypatch):
    monkeypatch.setattr(config, "TOOL_TIMEOUT_S", 0.05)
    toolkit = Toolkit(data_dir)
    attempts = []

    def slow_once(gstin):
        attempts.append(1)
        if len(attempts) == 1:
            time.sleep(0.2)
        return {"ok": True}

    monkeypatch.setattr(toolkit, "check_gstin", slow_once)
    assert call(toolkit, "check_gstin", gstin="X") == {"ok": True} and len(attempts) == 2
    monkeypatch.setattr(config, "TOOL_RETRIES", 0)
    monkeypatch.setattr(toolkit, "check_gstin", lambda gstin: time.sleep(0.2))
    assert "timed out after 0.05s (1 attempts)" in call(toolkit, "check_gstin", gstin="Y")["error"]


def test_second_identical_call_is_warned(data_dir):
    toolkit = Toolkit(data_dir)
    call(toolkit, "check_gstin", gstin="29AABCM2345D1ZR")
    assert "Repeated call" in call(toolkit, "check_gstin", gstin="29AABCM2345D1ZR")["error"]
