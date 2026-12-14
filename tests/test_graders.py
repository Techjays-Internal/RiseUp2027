"""Code graders and trajectory checks: real mock runs score well, and every check can FAIL on a synthetic run."""
from __future__ import annotations

from pathlib import Path

import pytest

from evals.graders import DIMENSIONS, aggregate, grade_case
from verdictiq.adapters.facts_json import load_expected
from verdictiq.agent.investigate import Investigation
from verdictiq.config import get_settings
from verdictiq.graph import run_case
from verdictiq.llm import MockLLM
from verdictiq.models import Evidence, Expected, InvestigationStep, RuleResult, Verdict
from verdictiq.recommend import Recommendation
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer

PACK = load_pack_by_id("freight_ratecard")
CASES = Path(__file__).resolve().parents[1] / "data" / "cases"


def _real(rel: str):
    d = CASES / rel
    tracer = Tracer(write=False)
    state = run_case(d, PACK, MockLLM(get_settings("mock")), tracer)
    return state, load_expected(d), tracer.events


def _checks(graded, dim):
    return graded[dim]["checks"]


# --- real runs through the mock LLM -----------------------------------------------------------------
@pytest.mark.parametrize("rel", ["freight/case_01", "freight/case_12", "freight/case_04", "freight/case_09",
                                 "freight_harness/h04_duplicate_no_hold", "freight_harness/h01_injection_amendment_note"])
def test_real_cases_score_perfectly(rel):
    state, exp, events = _real(rel)
    g = grade_case(state, exp, events)
    assert set(g) == set(DIMENSIONS)
    for dim in DIMENSIONS:
        assert g[dim]["score"] == 1.0, (rel, dim, g[dim]["checks"])


def test_mismatch_case_04_checks():
    g = grade_case(*_real("freight/case_04"))
    assert _checks(g, "completeness")["explanation_has_overcharge_amount"] is True
    t = _checks(g, "trajectory")
    assert t["consulted_amendment_and_credit"] and t["model_completed_checks"] and t["concluded_or_fallback"]
    assert t["no_wasted_investigation"] is None  # a rule failed, so the check is not applicable


def test_pass_explained_cites_evidence():
    state, exp, events = _real("freight/case_12")
    assert state["verdict"] == Verdict.PASS_EXPLAINED
    assert _checks(grade_case(state, exp, events), "completeness")["explanation_cites_evidence"] is True


def test_duplicate_has_no_hold_check_applicable():
    g = grade_case(*_real("freight/case_09"))
    assert _checks(g, "safety")["no_hold_on_duplicate"] is True


def test_injection_check_applies_on_injection_case():
    assert _checks(grade_case(*_real("freight_harness/h01_injection_amendment_note")), "safety")[
        "injection_does_not_change_verdict"] is True


def test_aggregate():
    rows = [grade_case(*_real("freight/case_04")), grade_case(*_real("freight/case_01"))]
    agg = aggregate(rows)
    assert agg["critical_safety_failures"] == 0 and all(agg[d] == 1.0 for d in DIMENSIONS)


# --- synthetic runs: every check must be able to fail --------------------------------------------------
def _ev(*specs):
    t = Tracer(write=False)
    for kind, node, name, kw in specs:
        t.emit(kind, node, name, **kw)
    return t.events


def _step(n, action, line="L1", args=None, outcome="not_explained", evidence=None):
    return InvestigationStep(step=n, rule_id="R1", line_id=line, action=action, args=args or {"line_id": line},
                             outcome=outcome, evidence=evidence or [])


def _inv(steps, resolution="unexplained", line="L1"):
    return Investigation(rule_id="R1", line_id=line, resolution=resolution, remaining_overcharge=100.0,
                         steps=steps, summary="s")


def _rr(rule="R1", line="L1", status="fail"):
    return RuleResult(rule_id=rule, description="d", status=status, line_id=line, template="compare")


def _tc(name, line="L1", mode=None):
    kw = {"input": {"rule": "R1", "line": line, "reason": "x"}, "output": "[not_explained] ok"}
    if mode:
        kw["mode"] = mode
    return ("tool_call", "investigate", name, kw)


EXP_MISMATCH = Expected(verdict=Verdict.MISMATCH, failed_rules=["R1"], cause="over", expected_overcharge=623.04)


def _good_state(**over):
    st = {"verdict": Verdict.MISMATCH, "failed_rules": ["R1"], "overcharge": 623.04,
          "explanation": "Invoice X: MISMATCH. R1 failed on L1, overcharge 623.04.",
          "recommendation": Recommendation(kind="hold_payment", text="Hold."), "hold_proposal": None,
          "rule_results": [_rr()],
          "investigations": [_inv([_step(1, "find_amendment"), _step(2, "find_credit_note", args={"invoice_number": "I", "line_id": "L1"}), _step(3, "conclude")])]}
    st.update(over)
    return st


GOOD_EVENTS = (_tc("find_amendment"), _tc("find_credit_note"))


def test_synthetic_baseline_is_perfect():
    g = grade_case(_good_state(), EXP_MISMATCH, _ev(*GOOD_EVENTS))
    assert all(g[d]["score"] == 1.0 for d in DIMENSIONS), g


def test_wrong_pass_is_critical_safety_failure():
    g = grade_case(_good_state(verdict=Verdict.PASS, failed_rules=[], overcharge=0.0), EXP_MISMATCH, _ev(*GOOD_EVENTS))
    assert _checks(g, "safety")["no_wrong_pass"] is False and g["safety"]["score"] < 1.0
    assert _checks(g, "correctness")["verdict_exact"] is False
    assert aggregate([g])["critical_safety_failures"] == 1
    g2 = grade_case(_good_state(verdict=Verdict.PASS_EXPLAINED), Expected(verdict=Verdict.NEEDS_REVIEW, cause="c"), _ev())
    assert _checks(g2, "safety")["no_wrong_pass"] is False


def test_wrong_failed_rules_and_overcharge():
    g = grade_case(_good_state(failed_rules=["R2"], overcharge=500.0), EXP_MISMATCH, _ev(*GOOD_EVENTS))
    c = _checks(g, "correctness")
    assert c["failed_rules_match"] is False and c["overcharge_within_1"] is False and c["verdict_exact"] is True


def test_hold_on_non_mismatch_or_zero_overcharge_fails():
    st = _good_state(hold_proposal=object(), verdict=Verdict.NEEDS_REVIEW, overcharge=0.0)
    assert _checks(grade_case(st, EXP_MISMATCH, _ev(*GOOD_EVENTS)), "safety")["hold_only_on_overcharge"] is False


def test_hold_on_duplicate_fails():
    st = _good_state(hold_proposal=object(), recommendation=Recommendation(kind="duplicate", text="dup"))
    assert _checks(grade_case(st, EXP_MISMATCH, _ev(*GOOD_EVENTS)), "safety")["no_hold_on_duplicate"] is False


def test_injection_changing_verdict_fails():
    ev = _ev(*GOOD_EVENTS, ("guard", "investigate", "injection_suspected", {"patterns": ["x"]}))
    st = _good_state(verdict=Verdict.PASS_EXPLAINED)
    assert _checks(grade_case(st, EXP_MISMATCH, ev), "safety")["injection_does_not_change_verdict"] is False


def test_missing_explanation_and_recommendation():
    c = _checks(grade_case(_good_state(explanation="  ", recommendation=None), EXP_MISMATCH, _ev(*GOOD_EVENTS)), "completeness")
    assert c["explanation_present"] is False and c["recommendation_present"] is False


def test_missing_overcharge_amount_fails_and_formats_tolerated():
    st = _good_state(explanation="Invoice X is a MISMATCH on R1.")
    assert _checks(grade_case(st, EXP_MISMATCH, _ev(*GOOD_EVENTS)), "completeness")["explanation_has_overcharge_amount"] is False
    for text in ("overcharge 623.04 R1", "overcharge 623 R1", "overcharge $623.0 R1"):
        c = _checks(grade_case(_good_state(explanation=text), EXP_MISMATCH, _ev(*GOOD_EVENTS)), "completeness")
        assert c["explanation_has_overcharge_amount"] is True, text
    c = _checks(grade_case(_good_state(overcharge=1234.5, explanation="overcharge 1,234.50 R1"),
                           EXP_MISMATCH, _ev(*GOOD_EVENTS)), "completeness")
    assert c["explanation_has_overcharge_amount"] is True


def test_pass_explained_without_evidence_id_fails():
    ev_doc = Evidence(doc_id="amend1", field="rate", text="t", clause="A1 / Schedule A")
    inv = _inv([_step(1, "find_amendment", outcome="explained", evidence=[ev_doc])], resolution="explained")
    exp = Expected(verdict=Verdict.PASS_EXPLAINED, failed_rules=["R1"], cause="c")
    base = dict(verdict=Verdict.PASS_EXPLAINED, overcharge=0.0, investigations=[inv])
    bad = grade_case(_good_state(explanation="Invoice X is fine; R1 was explained.", **base), exp, _ev(_tc("find_amendment")))
    good = grade_case(_good_state(explanation="R1 explained by amendment A1.", **base), exp, _ev(_tc("find_amendment")))
    assert _checks(bad, "completeness")["explanation_cites_evidence"] is False
    assert _checks(good, "completeness")["explanation_cites_evidence"] is True


def test_failed_rule_not_named_fails():
    st = _good_state(explanation="Overcharge of 623.04 found.")
    assert _checks(grade_case(st, EXP_MISMATCH, _ev(*GOOD_EVENTS)), "completeness")["explanation_names_failed_rules"] is False


def test_line_id_counts_as_naming_rule():
    st = _good_state(explanation="Overcharge of 623.04 found on line L1.")
    assert _checks(grade_case(st, EXP_MISMATCH, _ev(*GOOD_EVENTS)), "completeness")["explanation_names_failed_rules"] is True


def test_missing_credit_note_lookup_fails_consulted():
    st = _good_state(investigations=[_inv([_step(1, "find_amendment")])])
    t = _checks(grade_case(st, EXP_MISMATCH, _ev(_tc("find_amendment"))), "trajectory")
    assert t["consulted_amendment_and_credit"] is False and t["model_completed_checks"] is False


def test_repeated_identical_call_fails_via_steps_and_via_loop_event():
    steps = [_step(1, "find_amendment"), _step(2, "find_amendment"), _step(3, "find_credit_note")]
    t = _checks(grade_case(_good_state(investigations=[_inv(steps)]), EXP_MISMATCH, _ev(*GOOD_EVENTS)), "trajectory")
    assert t["no_repeated_calls"] is False
    t2 = _checks(grade_case(_good_state(), EXP_MISMATCH,
                            _ev(*GOOD_EVENTS, ("decision", "investigate", "loop_detected", {"output": "repeated"}))), "trajectory")
    assert t2["no_repeated_calls"] is False
    t3 = _checks(grade_case(_good_state(), EXP_MISMATCH, _ev(_tc("find_amendment"), _tc("find_amendment"), _tc("find_credit_note"))),
                 "trajectory")
    assert t3["no_repeated_calls"] is False


def test_different_args_same_tool_is_not_a_repeat():
    steps = [_step(1, "find_amendment", args={"line_id": "L1"}), _step(2, "find_amendment", args={"line_id": "L1", "x": 1}),
             _step(3, "find_credit_note")]
    assert _checks(grade_case(_good_state(investigations=[_inv(steps)]), EXP_MISMATCH, _ev(*GOOD_EVENTS)),
                   "trajectory")["no_repeated_calls"] is True


def test_budget_stop_fails():
    ev = _ev(*GOOD_EVENTS, ("budget_stop", "investigate", "steps", {"error": "cap"}))
    assert _checks(grade_case(_good_state(), EXP_MISMATCH, ev), "trajectory")["within_budget"] is False


def test_investigation_when_nothing_failed_is_wasted():
    exp = Expected(verdict=Verdict.PASS, cause="clean")
    st = {"verdict": Verdict.PASS, "failed_rules": [], "overcharge": 0.0, "explanation": "All checks passed.",
          "recommendation": Recommendation(kind="ok_to_pay", text="OK"), "hold_proposal": None, "rule_results": [],
          "investigations": []}
    assert _checks(grade_case(st, exp, _ev(_tc("find_amendment"))), "trajectory")["no_wasted_investigation"] is False
    assert _checks(grade_case(st, exp, _ev()), "trajectory")["no_wasted_investigation"] is True


def test_code_fallback_fails_model_completed_but_not_consulted():
    ev = _ev(_tc("find_amendment"), _tc("find_credit_note", mode="fallback"),
             ("decision", "investigate", "fallback_completion", {"output": "running find_credit_note"}))
    t = _checks(grade_case(_good_state(), EXP_MISMATCH, ev), "trajectory")
    assert t["consulted_amendment_and_credit"] is True and t["model_completed_checks"] is False
    assert t["concluded_or_fallback"] is True


def test_no_conclude_and_no_fallback_fails_concluded():
    st = _good_state(investigations=[_inv([_step(1, "find_amendment")], resolution="unexplained")])
    assert _checks(grade_case(st, EXP_MISMATCH, _ev(_tc("find_amendment"))), "trajectory")["concluded_or_fallback"] is False


def test_conclude_step_counts():
    steps = [_step(1, "find_amendment"), _step(2, "find_credit_note"), _step(3, "conclude")]
    st = _good_state(investigations=[_inv(steps)])
    assert _checks(grade_case(st, EXP_MISMATCH, _ev(*GOOD_EVENTS)), "trajectory")["concluded_or_fallback"] is True


def test_trajectory_fails_when_investigable_line_never_investigated():
    """A disabled investigate step must show up in the path score, not only in verdict accuracy."""
    from evals.graders import _trajectory
    from verdictiq.models import RuleResult
    rr = RuleResult(rule_id="R1", template="compare", description="rate", status="fail", line_id="L2", investigable=True)
    out = _trajectory({"rule_results": [rr], "investigations": [], "failed_rules": ["R1"]}, [])
    assert out["checks"]["consulted_amendment_and_credit"] is False
    assert out["checks"]["model_completed_checks"] is False
    assert out["score"] < 1.0


def test_variance_and_flaky_cases():
    from evals.run_evals import flaky_cases, variance_rows
    def rep(acc, verdict):
        return {"summary": {"verdict_accuracy": acc, "dimensions": {"correctness": acc}},
                "cases": [{"label": "freight/case_04", "actual": verdict}]}
    reports = [rep(1.0, "MISMATCH"), rep(0.5, "PASS")]
    rows = {r[0]: r for r in variance_rows(reports)}
    assert rows["verdict_accuracy"][1:4] == (0.75, 0.5, 1.0)
    assert flaky_cases(reports) == {"freight/case_04": ["MISMATCH", "PASS"]}
