"""Failure categoriser: maps one run's trace events to failure categories."""
import pytest

from evals.categorize import CATEGORIES, categorize
from evals.run_evals import _metrics
from verdictiq.trace import Tracer


def _events(*specs):
    t = Tracer(write=False)
    for kind, node, name, kw in specs:
        t.emit(kind, node, name, **kw)
    return t.events


CASES = {
    "wrong_tool": [("tool_error", "agent", "x", {"error_type": "unknown_tool"})],
    "bad_arguments": [("tool_error", "agent", "x", {"error_type": "invalid_args"})],
    "looped": [("decision", "agent", "loop_detected", {})],
    "gave_up_early": [("decision", "agent", "fallback_completion", {}),
                      ("tool_call", "agent", "explain", {"output": "[explained] ok"})],
    "hallucinated": [("decision", "explain", "fallback_template", {"output": "claim ungrounded in facts"})],
    "budget_stop": [("budget_stop", "agent", "", {})],
    "infra": [("retry", "llm", "", {})],
}


@pytest.mark.parametrize("cat", CATEGORIES)
def test_each_category_detected(cat):
    assert categorize(_events(*CASES[cat])) == [cat]


@pytest.mark.parametrize("err", ["request timed out", "HTTP 503"])
def test_infra_from_error_event(err):
    assert categorize(_events(("error", "llm", "", {"error": err}))) == ["infra"]


def test_hallucinated_contradicted():
    ev = _events(("decision", "explain", "fallback_template", {"output": "contradicted"}))
    assert categorize(ev) == ["hallucinated"]


def test_fallback_template_without_flags_is_clean():
    assert categorize(_events(("decision", "explain", "fallback_template", {"output": "fine"}))) == []


def test_fallback_completion_without_explained_is_not_gave_up():
    assert categorize(_events(("decision", "agent", "fallback_completion", {}))) == []


def test_clean_run_has_no_categories():
    ev = _events(("run_start", "graph", "", {}), ("node", "load", "", {}), ("run_end", "graph", "", {}))
    assert categorize(ev) == []


def test_metrics_include_cost_and_categories():
    base = {"verdict_ok": True, "rules_ok": True, "overcharge_ok": True, "actual": "PASS", "expected": "PASS",
            "error": None, "latency_ms": 1.0, "tokens": 0, "llm_calls": 0}
    rows = [dict(base, cost_usd=0.01, categories=["looped"]), dict(base, cost_usd=0.03, categories=[])]
    m = _metrics(rows)
    assert m["avg_cost_usd"] == 0.02
    assert m["failure_categories"] == {"looped": 1}
