"""Code-only recommendations: one concrete next action per verdict (mock LLM, no network)."""
from __future__ import annotations

import pytest

from verdictiq.adapters.facts_json import list_cases
from verdictiq.config import get_settings
from verdictiq.graph import run_case
from verdictiq.llm import MockLLM
from verdictiq.recommend import Recommendation, recommend
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer

PACK = load_pack_by_id("freight_ratecard")
DIRS = {d.name: d for d in list_cases("freight_ratecard")}


def _state(case: str):
    return run_case(DIRS[case], PACK, MockLLM(get_settings("mock")), Tracer(write=False))


@pytest.mark.parametrize("case,kind", [
    ("case_01", "ok_to_pay"),
    ("case_12", "ok_to_pay"),
    ("case_14", "ok_to_pay"),
    ("case_04", "hold_payment"),
    ("case_09", "duplicate"),
    ("q14_duplicate_invoice_case_space", "duplicate"),
    ("case_07", "corrected_invoice"),
    ("case_08", "corrected_invoice"),
    ("case_10", "confirm_contract"),
    ("q12_no_contract_number_single_contract", "confirm_contract"),
    ("q22_vendor_different_entity", "confirm_contract"),
    ("case_15", "review"),
    ("case_11", "cannot_check"),
])
def test_recommendation_kind(case, kind):
    state = _state(case)
    assert state["recommendation"].kind == kind
    assert recommend(state) == state["recommendation"]


def test_texts():
    assert _state("case_01")["recommendation"].text == "OK to pay."
    t12 = _state("case_12")["recommendation"].text
    assert t12.startswith("OK to pay. Explained by ") and "A1" in t12
    assert "CN" in _state("case_14")["recommendation"].text or "Explained by" in _state("case_14")["recommendation"].text
    t04 = _state("case_04")["recommendation"].text
    assert t04.startswith("Hold payment; ask ") and "623.04" in t04 and "credit note" in t04
    assert _state("case_09")["recommendation"].text.startswith("Do not pay: duplicate of ")
    assert _state("case_08")["recommendation"].text == "Ask the vendor for a corrected invoice: totals do not add up."
    assert _state("case_10")["recommendation"].text.startswith("Confirm the contract and vendor before paying: ")
    assert _state("case_15")["recommendation"].text.startswith("Send to a reviewer: ")
    t11 = _state("case_11")["recommendation"].text
    assert t11.startswith("Cannot check: ") and t11.endswith("Find the contract first.")


def test_review_prefers_warnings():
    state = _state("case_15")
    state["warnings"] = ["model output was malformed"]
    assert recommend(state).text == "Send to a reviewer: model output was malformed."


def test_model():
    assert Recommendation(kind="review", text="x").kind == "review"
