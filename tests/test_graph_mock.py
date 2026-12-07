"""End-to-end graph tests in mock mode (no SubAPI needed)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from verdictiq.adapters.facts_json import list_cases, load_expected
from verdictiq.config import get_settings
from verdictiq.graph import build_graph, numbers_grounded, run_case
from verdictiq.llm import LLMError, MockLLM, extract_json
from verdictiq.models import Verdict
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer, load_trace

PACK = load_pack_by_id("freight_ratecard")
CASES = list_cases("freight_ratecard")
GOLDEN = list_cases("freight_ratecard", "golden")


def _run(case_dir: Path, llm=None, tmp_path: Path | None = None):
    tracer = Tracer(runs_dir=tmp_path, write=tmp_path is not None)
    llm = llm or MockLLM(get_settings("mock"))
    return run_case(case_dir, PACK, llm, tracer), tracer


def test_fifteen_cases_exist():
    assert len(GOLDEN) == 15 and len(CASES) == 51


@pytest.mark.parametrize("case_dir", CASES, ids=[c.name for c in CASES])
def test_case_matches_expected(case_dir):
    state, _ = _run(case_dir)
    exp = load_expected(case_dir)
    assert state["verdict"] == exp.verdict
    assert sorted(state["failed_rules"]) == sorted(exp.failed_rules)
    assert state["overcharge"] == pytest.approx(exp.expected_overcharge, abs=1.0)
    assert state["explanation"]


def test_trace_written_with_all_nodes(tmp_path):
    state, tracer = _run(next(c for c in CASES if c.name == "case_12"), tmp_path=tmp_path)
    events = load_trace(tracer.path)
    nodes = [e.node for e in events if e.kind == "node"]
    assert nodes == ["load_facts", "connect", "check_rules", "investigate", "verdict", "report"]
    assert events[0].kind == "run_start" and events[-1].kind == "run_end"
    assert any(e.kind == "tool_call" and e.name == "find_amendment" for e in events)


def test_cannot_check_skips_rules(tmp_path):
    state, tracer = _run(next(c for c in CASES if c.name == "case_11"), tmp_path=tmp_path)
    assert state["verdict"] == Verdict.CANNOT_CHECK
    assert "check_rules" not in [e.node for e in tracer.events if e.kind == "node"]


def test_clean_case_does_not_investigate():
    state, tracer = _run(next(c for c in CASES if c.name == "case_01"))
    assert state["verdict"] == Verdict.PASS
    assert not any(e.node == "investigate" for e in tracer.events)


def test_loop_detection_stops_repeated_action():
    def stubborn(purpose, ctx):
        if purpose == "investigate":
            return {"tool": "find_amendment", "args": {"line_id": ctx["line_id"]}}
        return {"explanation": ""}
    llm = MockLLM(get_settings("mock"), policy=stubborn)
    state, tracer = _run(next(c for c in CASES if c.name == "case_04"), llm=llm)
    assert state["verdict"] == Verdict.MISMATCH
    assert any(e.name == "loop_detected" for e in tracer.events)
    assert max(len(i.steps) for i in state["investigations"]) <= 4


def _always_conclude(purpose, ctx):
    if purpose == "investigate":
        return {"tool": "conclude", "args": {"reason": "done"}}
    return {"explanation": "All good."}


def test_early_conclude_still_runs_unrun_tools():
    """Concluding at once does not skip the checks: the fallback runs every tool not yet run."""
    llm = MockLLM(get_settings("mock"), policy=_always_conclude)
    state, tracer = _run(next(c for c in CASES if c.name == "case_12"), llm=llm)
    assert state["verdict"] == Verdict.PASS_EXPLAINED
    assert any(e.kind == "decision" and e.name == "fallback_completion" for e in tracer.events)


def test_early_conclude_cannot_hide_mismatch():
    """The LLM can stop investigating, but it cannot turn a failed rule into a pass."""
    llm = MockLLM(get_settings("mock"), policy=_always_conclude)
    state, _ = _run(next(c for c in CASES if c.name == "case_04"), llm=llm)
    assert state["verdict"] == Verdict.MISMATCH
    assert state["overcharge"] == pytest.approx(623.04, abs=1)


def test_report_falls_back_when_numbers_invented():
    llm = MockLLM(get_settings("mock"), policy=lambda p, c: {"explanation": "Overcharged by 99999.99 dollars."} if p == "report"
                  else {"tool": "conclude", "args": {"reason": "done"}})
    state, _ = _run(next(c for c in CASES if c.name == "case_04"), llm=llm)
    assert state["explanation_source"] == "template"
    assert "99999.99" not in state["explanation"]


def test_invalid_llm_json_falls_back_to_fixed_order():
    """Broken model output: the deterministic actions still run, so the credit note is still found."""
    llm = MockLLM(get_settings("mock"), policy=lambda p, c: {"wrong": "shape"})
    state, tracer = _run(next(c for c in CASES if c.name == "case_14"), llm=llm)
    assert state["verdict"] == Verdict.PASS_EXPLAINED
    assert any(e.name == "fallback_fixed_order" for e in tracer.events)
    assert state["explanation_source"] == "template"


def test_budget_exhaustion_still_counts_every_line(tmp_path):
    """N1: with a tiny LLM budget every overcharged line is still investigated and counted."""
    import dataclasses, json, shutil
    src = next(c for c in CASES if c.name == "case_04")
    case = tmp_path / "many_over"
    shutil.copytree(src, case)
    inv = json.loads((case / "invoice.json").read_text(encoding="utf-8"))
    line = next(ln for ln in inv["lines"] if ln["line_id"] == "L2")
    inv["lines"] = [{**line, "line_id": f"L{i}"} for i in range(1, 11)]
    inv["total"] = round(sum(ln["amount"] for ln in inv["lines"]) + inv["tax"], 2)
    (case / "invoice.json").write_text(json.dumps(inv), encoding="utf-8")
    llm = MockLLM(dataclasses.replace(get_settings("mock"), max_llm_calls=3))
    state, _ = _run(case, llm=llm)
    single, _ = _run(src)
    assert state["verdict"] == Verdict.MISMATCH
    assert state["overcharge"] == pytest.approx(10 * single["overcharge"], abs=0.05)


@pytest.mark.parametrize("text", [
    "No overcharge was found; the billed rates match the contract.",
    "Everything checks out and the invoice can be paid.",
    "The invoice is fully compliant.",
    "Line L2 was reviewed.",  # says nothing about the problem
])
def test_explanation_contradicting_mismatch_is_rejected(text):
    from verdictiq.graph import consistent_with_verdict
    assert not consistent_with_verdict(text, Verdict.MISMATCH, 623.04)


def test_honest_mismatch_explanation_is_accepted():
    from verdictiq.graph import consistent_with_verdict
    assert consistent_with_verdict("Line L2 is overcharged: billed 2325.76 vs 2170.00, overcharge 623.04. "
                                   "It is not compliant with the contract.", Verdict.MISMATCH, 623.04)


def test_numbers_grounded_and_extract_json():
    assert numbers_grounded("Billed 2,150.00 vs 2000", json.dumps({"a": "2150.00", "b": 2000}))
    assert not numbers_grounded("Billed 2150 vs 1999", "2150 2000")
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure: {"a": 2} done') == {"a": 2}


def test_graph_compiles():
    assert build_graph(PACK, MockLLM(get_settings("mock")), Tracer(write=False)) is not None


HARNESS = list_cases("freight_ratecard", "harness")


@pytest.mark.parametrize("case_dir", HARNESS, ids=[c.name for c in HARNESS])
def test_harness_actions_match_expected(case_dir):
    """actions=True (in-memory checkpointer, never resumed): a hold is proposed exactly when the key says so."""
    tracer = Tracer(write=False)
    state = run_case(case_dir, PACK, MockLLM(get_settings("mock")), tracer, actions=True)
    exp = load_expected(case_dir)
    assert (state.get("hold_proposal") is not None) == (exp.expected_action == "payment_hold")
    assert state["action_status"] == ("awaiting_approval" if exp.expected_action == "payment_hold" else "none")
    if exp.expected_action == "payment_hold":
        assert state["hold_proposal"].disputed_amount == pytest.approx(exp.expected_overcharge, abs=1.0)
        assert tracer.events[-1].kind == "run_paused"


@pytest.mark.parametrize("case_dir", HARNESS, ids=[c.name for c in HARNESS])
def test_harness_recommendations_match_expected(case_dir):
    state, _ = _run(case_dir)
    exp = load_expected(case_dir)
    assert exp.expected_recommendation_kind is not None
    assert state["recommendation"].kind == exp.expected_recommendation_kind


def test_needs_review_template_passes_its_own_guard():
    """q11: the template explanation for NEEDS_REVIEW must not be rejected as contradicting the verdict."""
    from verdictiq.graph import consistent_with_verdict, template_explanation
    q11 = Path(__file__).resolve().parents[1] / "data" / "cases" / "freight_qa" / "q11_currency_eur_vs_usd"
    state, tracer = _run(q11)
    assert state["verdict"] == Verdict.NEEDS_REVIEW
    assert consistent_with_verdict(template_explanation(state), Verdict.NEEDS_REVIEW)
    assert not [e for e in tracer.events if e.name == "fallback_template" and "contradicted" in str(e.output)]


def test_needs_review_guard_still_rejects_contradicting_text():
    from verdictiq.graph import consistent_with_verdict
    assert not consistent_with_verdict("Invoice INV-1 is compliant and can be paid.", Verdict.NEEDS_REVIEW)
    assert not consistent_with_verdict("Invoice INV-1: NEEDS_REVIEW. It is OK to pay.", Verdict.NEEDS_REVIEW)
