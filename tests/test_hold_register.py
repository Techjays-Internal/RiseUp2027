"""Hold proposal, register round-trip and normalised lookup (no graph interrupt here)."""
from __future__ import annotations

from pathlib import Path

import pytest

from verdictiq.actions.hold import HoldRecord, Register, RegisterCorrupt, build_proposal
from verdictiq.config import get_settings
from verdictiq.graph import run_case
from verdictiq.llm import MockLLM
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer

CASE_04 = Path(__file__).resolve().parents[1] / "data" / "cases" / "freight" / "case_04"
HARNESS = Path(__file__).resolve().parents[1] / "data" / "cases" / "freight_harness"


@pytest.fixture(scope="module")
def state():
    tracer = Tracer(write=False)
    return run_case(CASE_04, load_pack_by_id("freight_ratecard"), MockLLM(get_settings("mock")), tracer)


def _record(proposal, decision="held"):
    return HoldRecord(proposal=proposal, decision=decision, by="local-user", reason="ok",
                      decided_at="2026-12-11T00:00:00+00:00")


def test_proposal_from_case_04(state):
    p = build_proposal(state, "run-1")
    assert p.disputed_amount == pytest.approx(623.04, abs=0.01)
    assert len(p.lines) == 1 and p.lines[0].line_id == "L2"
    assert p.lines[0].allowed_rate == 2170.00
    assert p.lines[0].billed_rate == 2325.76
    assert p.lines[0].clause == "Schedule A, clause 3.6"
    assert p.next_step == state["recommendation"].text  # the Task 8 hold_payment text
    assert p.next_step == f"Hold payment; ask {p.vendor} for a credit note of 623.04 {p.currency}."
    assert p.reason
    dump = p.model_dump_json()
    for r in state["rule_results"]:
        for e in r.evidence:
            assert e.text not in dump


def test_append_records_roundtrip(state, tmp_path):
    reg = Register(tmp_path / "sub" / "register.jsonl")
    rec = _record(build_proposal(state, "run-1"))
    reg.append(rec)
    reg.append(_record(build_proposal(state, "run-2"), "rejected"))
    got = reg.records()
    assert len(got) == 2 and got[0] == rec and got[1].decision == "rejected"


def test_find_held_normalises(state, tmp_path):
    reg = Register(tmp_path / "r.jsonl")
    p = build_proposal(state, "run-1")
    reg.append(_record(p))
    for v in (p.vendor.upper(), f"  {p.vendor.lower()}  ", p.vendor.replace(" ", "  ")):
        assert reg.find_held(v, p.invoice_number) is not None
    for n in (p.invoice_number.lower(), p.invoice_number.replace("-", " "), p.invoice_number.replace("-", "")):
        assert reg.find_held(p.vendor, n) is not None
    assert reg.find_held(p.vendor, "OTHER-1") is None
    assert reg.find_held("Someone Else", p.invoice_number) is None


def test_find_held_ignores_rejected(state, tmp_path):
    reg = Register(tmp_path / "r.jsonl")
    p = build_proposal(state, "run-1")
    reg.append(_record(p, "rejected"))
    assert reg.find_held(p.vendor, p.invoice_number) is None


def test_corrupt_line_raises(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text("{not json\n", encoding="utf-8")
    with pytest.raises(RegisterCorrupt, match="line 1"):
        Register(path).records()


def test_missing_file_is_empty(tmp_path):
    assert Register(tmp_path / "nope" / "r.jsonl").records() == []


def test_corrupt_utf8_raises(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_bytes(b"\xff\xfe not utf-8\n")
    with pytest.raises(RegisterCorrupt, match="line 1"):
        Register(path).records()


@pytest.mark.parametrize("case, credit_note", [("h03_injection_note_on_overcharge", False),
                                               ("h07_amendment_partly_explains", True)])
def test_proposal_uses_rate_in_force_when_r1_and_r8_tie(case, credit_note):
    """R1 (base) and R8 (in force) fail on the same line with the same remaining difference: use R8's rate."""
    st = run_case(HARNESS / case, load_pack_by_id("freight_ratecard"), MockLLM(get_settings("mock")), Tracer(write=False))
    p = build_proposal(st, "run-1")
    assert len(p.lines) == 1
    ln = p.lines[0]
    assert ln.allowed_rate == 2080.0
    assert ln.clause and "Amendment A1" in ln.clause and ln.doc_id.startswith("AMD-")
    if not credit_note:
        assert (ln.billed_rate - ln.allowed_rate) * ln.quantity == pytest.approx(ln.difference, abs=0.01)
    else:  # a partial credit note reduces the remaining amount below the rate difference
        assert ln.difference < (ln.billed_rate - ln.allowed_rate) * ln.quantity
    assert p.disputed_amount == pytest.approx(st["overcharge"], abs=0.01)
