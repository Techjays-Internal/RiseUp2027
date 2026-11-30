"""Fast checks of the deterministic parts (no model calls): uv run pytest -q"""

import json

from itc_agent.config import CASES_DIR
from itc_agent.data import load_case
from itc_agent.domain import canon_invoice, gstin_valid, invoice_features, make_gstin
from itc_agent.tools import Decision, Workspace, run_tool


def test_gstin_checksum_catches_one_digit_typo():
    g = make_gstin("33", "AAGFC2218M")
    assert gstin_valid(g)
    assert not gstin_valid(g[:8] + ("1" if g[8] != "1" else "2") + g[9:])


def test_invoice_number_features():
    assert canon_invoice("INV-0042") == canon_invoice("inv/042") == "INV42"
    assert invoice_features("KF-2026-1I5", "KF-2026-115")["same_after_ocr_cleanup"]
    assert not invoice_features("INV-0551", "INV-0552")["same_serial_number"]


def test_demo_case_numbers_from_problem_statement():
    ws = Workspace(load_case(CASES_DIR / "case_00"))
    answer = json.loads((CASES_DIR / "case_00" / "answer.json").read_text())
    ws.reconcile_exact()
    for rid, exp in answer["rows"].items():
        if exp["category"] != "MATCHED":
            ws.decisions[rid] = Decision(row_id=rid, category=exp["category"], linked_id=exp["linked_id"])
    s = ws.summary()
    assert (s["books_itc"], s["claim_now"], s["at_risk"], s["not_claimable"]) == (61650, 40050, 14400, 7200)
    assert s["books_itc"] == s["claim_now"] + s["at_risk"] + s["claim_next_period"] + s["not_claimable"] + s["undecided"]


def test_record_decisions_rejects_double_pairing_and_explains():
    ws = Workspace(load_case(CASES_DIR / "case_00"))
    ws.reconcile_exact()
    taken = ws.decisions["B05"].linked_id  # B05 was matched by code; B06 is its duplicate
    out = json.loads(run_tool(ws, None, "record_decisions", {"decisions": [{"row_id": "B06", "category": "TYPO_MATCH", "linked_id": taken}]}))
    assert out["results"][0]["ok"] is False
    assert "DUPLICATE_IN_BOOKS" in out["results"][0]["error"]


def test_invalid_arguments_come_back_as_sentences():
    ws = Workspace(load_case(CASES_DIR / "case_00"))
    out = json.loads(run_tool(ws, None, "record_decisions", {"decisions": [{"row_id": "B03", "category": "PROBABLY_FINE"}]}))
    assert out["error"].startswith("Invalid arguments for record_decisions")


def test_email_only_for_rows_that_cost_itc():
    ws = Workspace(load_case(CASES_DIR / "case_00"))
    ws.reconcile_exact()
    out = json.loads(run_tool(ws, None, "draft_supplier_email", {"gstin": ws.case.books[0].gstin, "row_ids": ["B01"]}))
    assert "error" in out and not ws.drafts


def test_tools_refuse_before_exact_pass_and_pending_work_lists_missing_drafts():
    ws = Workspace(load_case(CASES_DIR / "case_00"))
    assert "error" in json.loads(run_tool(ws, None, "find_candidates", {"row_ids": ["B03"]}))
    ws.reconcile_exact()
    run_tool(ws, None, "record_decisions", {"decisions": [{"row_id": "B03", "category": "NOT_FILED"}]})
    assert any("draft_supplier_email" in t for t in ws.pending_work())
