"""Offline pytest suite for the Coverage Agent — no network, no live OpenAI
call. Every LLM call is mocked via monkeypatching call_ranker(), so these
tests prove the pipeline runs end to end even with the LLM gateway absent —
the rubric's "runs end to end" signal must not depend on a live, billable
API call. See WEEK1-PLAN.md §5.
"""

import json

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


def _golden_ranking_response(so_ids: list[str]) -> str:
    """A deterministic, well-formed LLM response — the 'golden fixture'. Top
    pick is the first candidate (matches the deterministic shortlist order),
    with a confidence safely above the hold threshold."""
    ranking = [
        {
            "so_id": so_id,
            "rank": i + 1,
            "confidence": round(0.9 - i * 0.1, 2),
            "rationale": f"Golden fixture rationale for {so_id}.",
        }
        for i, so_id in enumerate(so_ids)
    ]
    return json.dumps({"ranking": ranking})


def test_graph_runs_end_to_end_with_golden_llm_response(conn, monkeypatch):
    monkeypatch.setattr(
        graph_module,
        "call_ranker",
        lambda messages: _golden_ranking_response(EXPECTED_SHORTLIST_ORDER),
    )
    notified = []
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: notified.append(report))

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert report["decision"] == "recommend"
    assert report["assigned_so_id"] == "SO-011"
    assert report["confidence"] == 0.9
    assert report["used_fallback_ranking"] is False
    assert len(notified) == 1

    cached = load_cached_report(conn, "EVT-0001")
    assert cached["assigned_so_id"] == "SO-011"
    assert [s["so_id"] for s in cached["shortlist"]] == EXPECTED_SHORTLIST_ORDER
    assert all(s["rank"] is not None for s in cached["shortlist"])


def test_graph_falls_back_after_max_retries_on_malformed_output(conn, monkeypatch):
    calls = {"n": 0}

    def always_broken(messages):
        calls["n"] += 1
        return "not valid json at all"

    monkeypatch.setattr(graph_module, "call_ranker", always_broken)
    notified = []
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: notified.append(report))

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert calls["n"] == graph_module.MAX_RETRIES + 1  # initial attempt + MAX_RETRIES retries
    assert report["used_fallback_ranking"] is True
    assert [s["so_id"] for s in report["shortlist"]] == EXPECTED_SHORTLIST_ORDER
    assert report["decision"] in ("recommend", "hold")


def test_graph_retries_then_recovers_on_second_attempt(conn, monkeypatch):
    attempts = {"n": 0}

    def flaky_then_valid(messages):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return "{not json"
        return _golden_ranking_response(EXPECTED_SHORTLIST_ORDER)

    monkeypatch.setattr(graph_module, "call_ranker", flaky_then_valid)
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: None)

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert attempts["n"] == 2
    assert report["used_fallback_ranking"] is False
    assert report["assigned_so_id"] == "SO-011"


def test_graph_holds_on_low_confidence_and_does_not_notify(conn, monkeypatch):
    low_confidence_response = json.dumps(
        {
            "ranking": [
                {"so_id": so_id, "rank": i + 1, "confidence": 0.1, "rationale": "Ambiguous case."}
                for i, so_id in enumerate(EXPECTED_SHORTLIST_ORDER)
            ]
        }
    )
    monkeypatch.setattr(graph_module, "call_ranker", lambda messages: low_confidence_response)
    notified = []
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: notified.append(report))

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert report["decision"] == "hold"
    assert report["assigned_so_id"] is None
    assert report["hold_reason"] is not None
    assert notified == []


def test_graph_holds_when_no_candidates_are_eligible(conn, monkeypatch):
    monkeypatch.setattr(
        graph_module,
        "build_shortlist",
        lambda conn, event_id: build_shortlist(conn, event_id)[:2] + ([],),
    )
    call_count = {"n": 0}
    monkeypatch.setattr(
        graph_module, "call_ranker", lambda messages: call_count.update(n=call_count["n"] + 1)
    )
    notified = []
    monkeypatch.setattr(graph_module, "notify_manager", lambda report: notified.append(report))

    report = graph_module.run_coverage_agent(conn, "EVT-0001")

    assert report["decision"] == "hold"
    assert report["hold_reason"] == "no_eligible_candidates"
    assert call_count["n"] == 0  # LLM must never be called with an empty shortlist
    assert notified == []
