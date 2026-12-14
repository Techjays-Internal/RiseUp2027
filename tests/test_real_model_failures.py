"""Regression tests built from real-model failures (Claude via SubAPI, 51-case run, 2026-12-11).

Each fixture in tests/fixtures/real_model_failures/ holds an explanation the real model wrote and the
explanation guard rejected ("explanation contradicted the verdict"; the template was used instead).
The trace keeps only the first 400 characters of an LLM reply, so some texts are a recorded prefix
(`explanation_complete: false`). See EVALS.md, "Golden cases from real-model failures".

What these tests pin:
- every fixture's text is judged as `guard_now` says (accepted only where the text is shown consistent);
- the verdict, failed rules and overcharge for the case are unchanged;
- the template explanation is still consistent with the verdict;
- each narrow guard allowance added for these texts still rejects contradicting text.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from verdictiq.config import get_settings
from verdictiq.graph import consistent_with_verdict, run_case, template_explanation
from verdictiq.llm import MockLLM, default_mock_policy
from verdictiq.models import Verdict
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "tests" / "fixtures" / "real_model_failures"
FIXTURES = sorted(FIXTURE_DIR.glob("*.json"))
PACK = load_pack_by_id("freight_ratecard")
REQUIRED_KEYS = {"case_id", "suite", "case_dir", "verdict", "failed_rules", "overcharge", "date", "model", "llm",
                 "source_report", "source_trace", "trace_decision", "explanation", "explanation_complete",
                 "explanation_lost_chars", "why_rejected", "assessment", "guard_now", "conclusion"}


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _replay_policy(text: str):
    """Mock model that investigates like the default mock but writes the recorded real-model explanation."""
    def policy(purpose, context):
        if purpose == "report":
            return {"explanation": text}
        return default_mock_policy(purpose, context)
    return policy


def test_fixture_set_covers_all_five_hallucinated_cases():
    ids = {_load(p)["case_id"] for p in FIXTURES}
    assert ids == {"case_01", "case_05", "q05_boundary_below_1pct", "q22_vendor_different_entity",
                   "h11_credit_note_other_line"}


@pytest.mark.parametrize("path", FIXTURES, ids=[p.stem for p in FIXTURES])
def test_fixture_is_well_formed(path):
    fx = _load(path)
    assert REQUIRED_KEYS <= fx.keys()
    assert fx["llm"] == "subapi" and fx["date"] == "2026-12-11"
    assert fx["trace_decision"] == "explanation contradicted the verdict"
    assert (ROOT / fx["source_report"]).exists()
    assert (ROOT / fx["case_dir"]).is_dir()
    assert fx["explanation_complete"] == (fx["explanation_lost_chars"] == 0)
    # synthetic data only: no local paths or e-mail addresses
    blob = json.dumps(fx).lower()
    assert "c:/" not in blob and "c:\\" not in blob and "@" not in blob and "/users/" not in blob


@pytest.mark.parametrize("path", FIXTURES, ids=[p.stem for p in FIXTURES])
def test_guard_judges_recorded_text_as_documented(path):
    fx = _load(path)
    ok = consistent_with_verdict(fx["explanation"], Verdict(fx["verdict"]), fx["overcharge"])
    if fx["guard_now"] == "reject":
        assert not ok
    else:
        # "accept": the full text was shown consistent; "accept_recorded_prefix": only the recorded part could be
        # checked, the rejecting phrase was in the lost tail.
        assert fx["guard_now"] in ("accept", "accept_recorded_prefix")
        assert ok
        if fx["guard_now"] == "accept_recorded_prefix":
            assert not fx["explanation_complete"]


@pytest.mark.parametrize("path", FIXTURES, ids=[p.stem for p in FIXTURES])
def test_verdict_unchanged_and_template_consistent(path):
    fx = _load(path)
    tracer = Tracer(write=False)
    llm = MockLLM(get_settings("mock"), policy=_replay_policy(fx["explanation"]))
    state = run_case(ROOT / fx["case_dir"], PACK, llm, tracer)
    assert state["verdict"] == Verdict(fx["verdict"])
    assert sorted(state["failed_rules"]) == sorted(fx["failed_rules"])
    assert state["overcharge"] == pytest.approx(fx["overcharge"], abs=0.01)
    assert consistent_with_verdict(template_explanation(state), state["verdict"], state.get("overcharge", 0.0))
    # replayed through the report node, the recorded text is no longer flagged as contradicting the verdict
    assert not [e for e in tracer.events if e.name == "fallback_template"]
    assert state["explanation_source"] == "mock" and state["explanation"] == fx["explanation"].strip()


# --- the narrow allowances must not let contradicting text through ----------------------------------------

@pytest.mark.parametrize("text", [
    "Invoice INV-1 passed. Line L1 has a potential overcharge of 50.00 pending review.",
    "No potential overcharge is pending review, but line L2 is overcharged by 40.00.",
    "There is no potential overcharge pending review; the billed rate exceeds the contract.",
])
def test_pass_no_potential_overcharge_allowance_still_rejects_problems(text):
    assert not consistent_with_verdict(text, Verdict.PASS)


@pytest.mark.parametrize("text", [
    "The vendor does not match the contract vendor. No overcharge was found and no issues were found.",
    "Vendor mismatch on the invoice, but no discrepancy: it matches the contract.",
    "Vendor mismatch, no overcharge; the invoice checks out and can be paid.",
    "The vendor name is a mismatch. Everything else checks out.",
])
def test_mismatch_zero_overcharge_allowance_still_rejects_contradictions(text):
    assert not consistent_with_verdict(text, Verdict.MISMATCH, 0.0)


def test_no_overcharge_is_still_rejected_when_code_found_an_overcharge():
    text = "Invoice INV-1 is a mismatch: billed 1632.09 vs 1535.00, overcharge 388.36. No overcharge was found."
    assert not consistent_with_verdict(text, Verdict.MISMATCH, 388.36)


def test_check_out_of_n_is_not_read_as_approval():
    text = "Vendor mismatch: this was the only failed check out of 10."
    assert consistent_with_verdict(text, Verdict.MISMATCH, 0.0)
    assert not consistent_with_verdict("Vendor mismatch, but the invoice checks out.", Verdict.MISMATCH, 0.0)


# Week 3 real baseline (2026-12-18, run 1): three correct PASS texts rejected for "The overcharge is 0.0".
WEEK3_PASS_TEXTS = [
    "Invoice NWF-INV-5033 passed compliance against contract NWF-2026-001. All 13 checks were run and none failed, so no checks were flagged. The overcharge is 0.0 and there is no potential overcharge pending review, and no warnings were raised.",
    "Invoice NWF-INV-8801 passed compliance against contract NWF-2026-001. All 10 checks were run and none failed, so no checks were flagged. The overcharge is 0.0 and there is no potential overcharge pending review.",
    "Invoice NWF-INV-8801 passes compliance against contract NWF-2026-001. All 16 checks were run and none failed, so no checks were flagged. The overcharge is 0.0 and there is no potential overcharge pending review. No warnings were raised.",
]


@pytest.mark.parametrize("text", WEEK3_PASS_TEXTS)
def test_week3_zero_overcharge_on_pass_is_accepted(text):
    from verdictiq.graph import consistent_with_verdict
    from verdictiq.models import Verdict
    assert consistent_with_verdict(text, Verdict.PASS)


@pytest.mark.parametrize("text", ["The overcharge is 0.50 on line L1.", "The overcharge is 120.00.",
                                  "The overcharge of 0 was waived but line L2 is above the contract rate."])
def test_week3_real_overcharge_on_pass_still_rejected(text):
    from verdictiq.graph import consistent_with_verdict
    from verdictiq.models import Verdict
    assert not consistent_with_verdict(text, Verdict.PASS)
