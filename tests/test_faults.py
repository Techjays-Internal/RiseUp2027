"""Fault injection (VERDICTIQ_FAULTS / --fault): every provoked failure ends cleanly, never in a wrong PASS."""
from __future__ import annotations

import pytest
from typer.testing import CliRunner

from verdictiq.adapters.facts_json import list_cases
from verdictiq.cli import app
from verdictiq.config import get_settings
from verdictiq.graph import run_case
from verdictiq.harness.faults import Faults, parse_faults
from verdictiq.llm import MockLLM
from verdictiq.models import Verdict
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer

PACK = load_pack_by_id("freight_ratecard")
CASES = {c.name: c for c in list_cases("freight_ratecard")}


def _run(case: str, faults: Faults | None):
    tracer = Tracer(write=False)
    return run_case(CASES[case], PACK, MockLLM(get_settings("mock")), tracer, faults=faults), tracer


def test_parse_examples():
    spec = "find_amendment=raise;find_credit_note=empty;llm=timeout:1,http500:1;apply_tolerance=malformed"
    assert parse_faults(spec) == Faults(
        tools={"find_amendment": "raise", "find_credit_note": "empty", "apply_tolerance": "malformed"},
        llm=["timeout", "http500"])
    assert parse_faults("llm=http500:2") == Faults(tools={}, llm=["http500", "http500"])
    assert parse_faults("") == Faults() and parse_faults("   ") == Faults()


def test_faults_queue_and_lookup():
    f = parse_faults("find_amendment=raise;llm=timeout:1")
    assert f.tool_fault("find_amendment") == "raise" and f.tool_fault("apply_tolerance") is None
    assert f.next_llm_fault() == "timeout" and f.next_llm_fault() is None


@pytest.mark.parametrize("spec", ["find_amendment", "nope=raise", "find_amendment=explode", "llm=timeout:x",
                                  "llm=slow:1", "conclude=raise"])
def test_parse_errors(spec):
    with pytest.raises(ValueError) as exc:
        parse_faults(spec)
    assert spec.split(",")[0] in str(exc.value) or spec in str(exc.value)


def test_cli_bad_fault_exits_2():
    res = CliRunner().invoke(app, ["run", "--case", "case_04", "--llm", "mock", "--fault", "x=y"])
    assert res.exit_code == 2
    assert "Traceback" not in res.output
    assert "x=y" in res.output


def test_killed_amendment_tool_case_12_needs_review():
    state, tracer = _run("case_12", parse_faults("find_amendment=raise"))
    assert state["verdict"] == Verdict.NEEDS_REVIEW
    assert state["verdict"] not in (Verdict.PASS, Verdict.PASS_EXPLAINED)
    assert any(e.kind == "tool_error" and e.name == "find_amendment" for e in tracer.events)


def test_empty_credit_note_tool_case_14_needs_review():
    state, tracer = _run("case_14", parse_faults("find_credit_note=empty"))
    assert state["verdict"] == Verdict.NEEDS_REVIEW
    assert any(e.kind == "tool_error" and e.meta["error_type"] == "empty_result" for e in tracer.events)


def test_malformed_tool_on_case_04_never_pass():
    state, _ = _run("case_04", parse_faults("apply_tolerance=malformed"))
    assert state["verdict"] in (Verdict.MISMATCH, Verdict.NEEDS_REVIEW)


def test_llm_timeout_fault_retried_in_mock(monkeypatch):
    monkeypatch.setattr("verdictiq.llm.time.sleep", lambda s: None)
    state, tracer = _run("case_04", parse_faults("llm=timeout:1"))
    retries = [e for e in tracer.events if e.kind == "retry"]
    assert len(retries) == 1 and retries[0].name == "timeout"
    assert state["verdict"] == Verdict.MISMATCH


def test_llm_http500_faults_exhaust_retries_still_deterministic(monkeypatch):
    monkeypatch.setattr("verdictiq.llm.time.sleep", lambda s: None)
    state, tracer = _run("case_04", parse_faults("llm=http500:3"))
    assert [e.name for e in tracer.events if e.kind == "retry"] == ["http_5xx", "http_5xx"]
    assert state["verdict"] == Verdict.MISMATCH
    assert state["overcharge"] == pytest.approx(623.04, abs=0.01)


@pytest.mark.parametrize("mode", ["raise", "empty", "malformed"])
def test_tool_fault_recommendation_is_fixed_text(mode):
    """The NEEDS_REVIEW recommendation is code text: no raw ERROR/HINT strings from the tool error."""
    state, _ = _run("case_12", parse_faults(f"find_amendment={mode}"))
    assert state["verdict"] == Verdict.NEEDS_REVIEW
    text = state["recommendation"].text
    assert "ERROR" not in text and "HINT" not in text and "injected" not in text
    assert text == "Send to a reviewer: a check could not be completed (see trace)."


@pytest.mark.parametrize("mode", ["raise", "empty", "malformed"])
def test_tool_failure_hint_not_empty(mode):
    from verdictiq.agent.tools import TOOLS, run_tool
    err = run_tool(TOOLS["find_amendment"], None, None, fault=mode)  # the fault fires before the tool body
    assert err.hint.strip()


@pytest.mark.parametrize("case_name,tool", [("case_12", "find_amendment"), ("case_14", "find_credit_note")])
def test_unexpected_type_tool_payload_is_never_a_pass(case_name, tool):
    """Week 2 feedback: a tool that returns a wrong-typed payload (badtype fault) must end in a safe verdict."""
    from verdictiq.rules.engine import load_pack_by_id
    from verdictiq.trace import Tracer
    case_dir = next(c for c in list_cases("freight_ratecard") if c.name == case_name)
    tracer = Tracer(run_id=f"t-badtype-{case_name}")
    state = run_case(case_dir, load_pack_by_id("freight_ratecard"), MockLLM(get_settings("mock")), tracer,
                     faults=parse_faults(f"{tool}=badtype"))
    assert state["verdict"] in (Verdict.NEEDS_REVIEW, Verdict.MISMATCH)
    assert any(e.kind == "tool_error" for e in tracer.events)
