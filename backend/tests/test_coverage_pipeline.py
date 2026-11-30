"""Offline pytest suite for the Coverage Agent — no network, no live LLM call.

The model-driven ranking (agent_loop.run_agentic_rank) is mocked via
monkeypatching, so these tests prove the graph (hold / retry / deterministic
fallback) runs end to end even with the LLM gateway absent — the rubric's
"runs end to end" signal must not depend on a live, billable API call.
"""

import pytest

from app.coverage import graph as graph_module
from app.coverage.report import load_cached_report
from app.coverage.shortlist import build_shortlist

EXPECTED_SHORTLIST_ORDER = ["SO-011", "SO-001", "SO-015", "SO-005", "SO-007"]


def test_seeded_dataset_has_the_demo_absence_event(conn):
    row = conn.execute("SELECT * FROM absence_events WHERE event_id = ?", ("EVT-0001",)).fetchone()
    assert row is not None
    assert row["status"] == "open"


def test_shortlist_is_deterministic(conn):
    event, territory, candidates = build_shortlist(conn, "EVT-0001")
    assert event.so_id == "SO-004"
    assert territory.territory_id == "TR-SO1"
    assert [c.so_id for c in candidates] == EXPECTED_SHORTLIST_ORDER


def _golden_result(so_ids: list[str], top_confidence: float = 0.9) -> dict:
    """A deterministic, well-formed agentic result — the 'golden fixture'. Shape
    matches run_agentic_rank's return: ranking + inline trace + used_fallback."""
    ranking = [
        {
            "so_id": so_id,
            "rank": i + 1,
            "confidence": round(top_confidence - i * 0.1, 2),
            "rationale": f"Golden fixture rationale for {so_id}.",
        }
        for i, so_id in enumerate(so_ids)
    ]
    trace = [
        {"step": 1, "type": "llm", "name": "mock", "tokens_in": 100, "tokens_out": 20, "latency_ms": 5, "summary": "1 tool call(s)"},
        {"step": 1, "type": "tool", "name": "list_candidate_sos", "args": {}, "latency_ms": 0, "summary": "candidates"},
        {"step": 2, "type": "llm", "name": "mock", "tokens_in": 200, "tokens_out": 40, "latency_ms": 5, "summary": "final answer"},
    ]
    return {"ranking": ranking, "trace": trace, "used_fallback": False}


def test_graph_runs_end_to_end_with_golden_response(conn, monkeypatch):
    monkeypatch.setattr(
        graph_module, "run_agentic_rank",
        lambda conn, event_id: _golden_result(EXPECTED_SHORTLIST_ORDER),
    )
    notified = []
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: notified.append(report))

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert report["decision"] == "recommend"
    assert report["assigned_so_id"] == "SO-011"
    assert report["confidence"] == 0.9
    assert report["used_fallback_ranking"] is False
    # the inline trace is returned on every run
    assert report["trace_summary"]["tool_calls"] >= 1
    assert report["trace_summary"]["llm_calls"] >= 1
    assert len(notified) == 1

    cached = load_cached_report(conn, "EVT-0001")
    assert cached["assigned_so_id"] == "SO-011"
    assert all(s["rank"] is not None for s in cached["shortlist"])


def test_graph_falls_back_after_max_retries(conn, monkeypatch):
    calls = {"n": 0}

    def always_empty(conn, event_id):
        calls["n"] += 1
        return {"ranking": None, "trace": [], "used_fallback": True}

    monkeypatch.setattr(graph_module, "run_agentic_rank", always_empty)
    notified = []
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: notified.append(report))

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert calls["n"] == graph_module.MAX_RETRIES + 1  # initial attempt + retries
    assert report["used_fallback_ranking"] is True
    assert [s["so_id"] for s in report["shortlist"]] == EXPECTED_SHORTLIST_ORDER
    assert report["decision"] in ("recommend", "hold")


def test_graph_retries_then_recovers(conn, monkeypatch):
    attempts = {"n": 0}

    def flaky_then_valid(conn, event_id):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return {"ranking": None, "trace": [], "used_fallback": True}
        return _golden_result(EXPECTED_SHORTLIST_ORDER)

    monkeypatch.setattr(graph_module, "run_agentic_rank", flaky_then_valid)
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: None)

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert attempts["n"] == 2
    assert report["used_fallback_ranking"] is False
    assert report["assigned_so_id"] == "SO-011"


def test_graph_holds_on_low_confidence_and_does_not_notify(conn, monkeypatch):
    monkeypatch.setattr(
        graph_module, "run_agentic_rank",
        lambda conn, event_id: _golden_result(EXPECTED_SHORTLIST_ORDER, top_confidence=0.1),
    )
    notified = []
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: notified.append(report))

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert report["decision"] == "hold"
    assert report["assigned_so_id"] is None
    assert report["hold_reason"] is not None
    assert notified == []


def test_graph_holds_when_no_candidates_are_eligible(conn, monkeypatch):
    monkeypatch.setattr(
        graph_module, "build_shortlist",
        lambda conn, event_id: build_shortlist(conn, event_id)[:2] + ([],),
    )
    call_count = {"n": 0}

    def must_not_run(conn, event_id):
        call_count["n"] += 1
        return {"ranking": None, "trace": [], "used_fallback": True}

    monkeypatch.setattr(graph_module, "run_agentic_rank", must_not_run)
    notified = []
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: notified.append(report))

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert report["decision"] == "hold"
    assert report["hold_reason"] == "no_eligible_candidates"
    assert call_count["n"] == 0  # the model must never be invoked with an empty shortlist
    assert notified == []
