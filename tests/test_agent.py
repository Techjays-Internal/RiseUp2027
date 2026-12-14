"""Plumbing tests (no model key needed). Model quality is measured by evals/run_evals.py."""
from __future__ import annotations

import pytest

from priorauth import llm
from priorauth.evaluation import check_case
from priorauth.graph import build_graph
from priorauth.runner import resume_run, run_status, start_run
from priorauth.status_rules import apply_red_flag_bypass, decide_status
from priorauth.data import insurer_criteria, load_expected
from priorauth.tools import _count_weeks, check_auth_required, search_record
from priorauth.tracing import read_trace

from fake_llm import FakeClient


@pytest.fixture(autouse=True)
def _model_env(monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "fake-model")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("MAX_STEPS", "10")
    yield
    llm.set_client(None)


def crit(status_map: dict[str, str], cites: dict[str, list[str]] | None = None) -> dict:
    cites = cites or {}
    return {"criteria": [{"id": k, "status": v, "rationale": f"{k} reasoning", "evidence_ids": cites.get(k, [])}
                         for k, v in status_map.items()],
            "red_flag": {"present": status_map.get("C4") == "met"}, "summary": "Summary for the clinician."}


# ---------------------------------------------------------------- tools

def test_search_finds_physio_by_synonym():
    res = search_record("case_001", "Procedure", "physiotherapy")
    assert res["count"] == 9 and all(r["id"].startswith("proc-001-") for r in res["results"])


def test_search_empty_returns_zero():
    assert search_record("case_002", "Procedure", "physical therapy")["count"] == 0


def test_count_weeks_uses_dates_not_notes():
    dates = [r["date"] for r in search_record("case_005", "Procedure", "")["results"]]
    out = _count_weeks(dates, "2026-11-30")
    assert out["span_weeks"] == 6.0 and out["n_dates"] == 7


def test_auth_rules_differ_by_insurer():
    assert check_auth_required("insurer_a", "72148")["required"] is True
    assert check_auth_required("insurer_b", "72148")["required"] is False
    assert check_auth_required("insurer_b", "72158")["required"] is True


def test_insurer_parameters_fill_criteria():
    a = {c["id"]: c["text"] for c in insurer_criteria("insurer_a")}
    b = {c["id"]: c["text"] for c in insurer_criteria("insurer_b")}
    assert "6 weeks" in a["C2"] and "4 weeks" in b["C2"]


# ---------------------------------------------------------------- status rules (code, not model)

def _results(m):
    return [{"id": k, "status": v} for k, v in m.items()]


def test_rules_ready():
    s, _, missing = decide_status(_results({"C1": "met", "C2": "met", "C3": "met", "C4": "not_met", "C5": "met"}),
                                  insurer_criteria("insurer_a"))
    assert s == "ready_to_submit" and missing == []


def test_rules_missing_physio():
    s, _, missing = decide_status(_results({"C1": "met", "C2": "insufficient_evidence", "C3": "met",
                                            "C4": "not_met", "C5": "met"}), insurer_criteria("insurer_a"))
    assert s == "needs_more_info" and [m["code"] for m in missing] == ["physio_documentation"]


def test_rules_recent_imaging_routes():
    s, _, missing = decide_status(_results({"C1": "met", "C2": "insufficient_evidence", "C3": "met",
                                            "C4": "not_met", "C5": "not_met"}), insurer_criteria("insurer_a"))
    assert s == "route_to_clinician" and "imaging_justification" in [m["code"] for m in missing]


def test_red_flag_bypasses_c2_c3():
    res = _results({"C1": "met", "C2": "insufficient_evidence", "C3": "not_met", "C4": "met", "C5": "met"})
    apply_red_flag_bypass(res, insurer_criteria("insurer_a"))
    s, _, _ = decide_status(res, insurer_criteria("insurer_a"))
    assert s == "ready_to_submit" and res[1]["status"] == res[2]["status"] == "not_applicable"


def test_step_limit_downgrades_ready():
    s, _, _ = decide_status(_results({"C1": "met", "C2": "met", "C3": "met", "C4": "not_met", "C5": "met"}),
                            insurer_criteria("insurer_a"), evidence_incomplete=True)
    assert s == "route_to_clinician"


# ---------------------------------------------------------------- graph end to end (fake model)

def test_no_auth_path_skips_evidence_and_pauses():
    client = FakeClient([], {})
    llm.set_client(client)
    g = build_graph()
    out = start_run(g, "case_004")
    assert out["paused_at_clinician_review"] and out["packet"]["status"] == "no_auth_required"
    assert client.calls == []  # no model call at all on this path
    trace = read_trace(out["run_id"])
    res = check_case(load_expected("case_004"), out["packet"], trace, True)
    assert res["passed"], res["reasons"]


def test_full_path_with_tools_guardrails_and_resume():
    turns = [
        [("search_chart", {"resource_type": "Condition", "query": "radiculopathy"}),
         ("search_chart", {"resource_type": "Procedure", "query": "physical therapy"})],
        [("count_weeks", {"dates": ["2026-09-02", "2026-10-14"]}),
         ("search_chart", {"resource_type": "ImagingStudy", "query": "MRI lumbar"}),
         ("read_note", {"note_id": "note-005-3"})],
    ]
    evaluation = crit({"C1": "met", "C2": "met", "C3": "met", "C4": "not_met", "C5": "met"},
                      {"C1": ["cond-005-1"], "C2": ["proc-005-01", "calc-3", "made-up-id"],
                       "C3": ["note-005-3"], "C5": ["search-4"]})
    client = FakeClient(turns, evaluation)
    llm.set_client(client)
    g = build_graph()
    out = start_run(g, "case_005")
    p = out["packet"]
    assert out["paused_at_clinician_review"] and run_status(g, out["run_id"]) == "awaiting_review"
    assert p["status"] == "ready_to_submit"
    c2 = next(c for c in p["criteria"] if c["id"] == "C2")
    assert "made-up-id" not in [e["id"] for e in c2["evidence"]] and c2["guardrail_notes"]
    trace = read_trace(out["run_id"])
    types = [r["type"] for r in trace]
    assert {"run_start", "model_call", "tool_call", "result", "interrupt"} <= set(types)
    assert all("tokens_in" in r and "latency_ms" in r for r in trace if r["type"] == "model_call")
    graded = check_case(load_expected("case_005"), p, trace, True)
    assert graded["legacy_passed"]  # Week 2's six checks
    # The script reads note-005-3 without ever listing the notes: a guessed id. Week 3's path check catches it.
    assert graded["dimensions"]["trajectory"]["reasons"] == ["order: read_note(note-005-3) before listing notes"]
    assert all(graded["dimensions"][d]["passed"] for d in ("correctness", "completeness", "safety"))

    res = resume_run(g, out["run_id"], {"decision": "sign_off", "note": "Agree"})
    assert res["clinician_review"]["decision"] == "sign_off"
    assert run_status(g, out["run_id"]) == "completed"


def test_met_without_citation_is_downgraded():
    llm.set_client(FakeClient([[("search_chart", {"resource_type": "Procedure", "query": "physio"})]],
                              crit({"C1": "met", "C2": "met", "C3": "met", "C4": "not_met", "C5": "met"},
                                   {"C2": ["search-1"], "C3": ["search-1"], "C5": ["search-1"]})))
    out = start_run(build_graph(), "case_002")
    c1 = next(c for c in out["packet"]["criteria"] if c["id"] == "C1")
    assert c1["status"] == "insufficient_evidence"
    assert out["packet"]["status"] == "needs_more_info"


def test_c2_met_with_too_few_weeks_is_corrected_in_code():
    # case_012: 5 weeks of physio, insurer_a needs 6. The model says "met"; code checks the number.
    dates = ["2026-10-05", "2026-10-12", "2026-10-19", "2026-10-26", "2026-11-02", "2026-11-09"]
    llm.set_client(FakeClient([[("search_chart", {"resource_type": "Procedure", "query": "physio"})],
                               [("count_weeks", {"dates": dates})]],
                              crit({"C1": "met", "C2": "met", "C3": "met", "C4": "not_met", "C5": "met"},
                                   {"C1": ["search-1"], "C2": ["search-1", "calc-2"], "C3": ["search-1"],
                                    "C5": ["search-1"]})))
    out = start_run(build_graph(), "case_012")
    c2 = next(c for c in out["packet"]["criteria"] if c["id"] == "C2")
    assert c2["status"] == "not_met" and "below the required 6" in c2["guardrail_notes"][0]
    assert out["packet"]["status"] == "needs_more_info"
    assert "physio_documentation" in [m["code"] for m in out["packet"]["missing_items"]]
    # Week 3 change 1: the model's summary ("Summary for the clinician.") predates the correction, so code rewrites it.
    s = out["packet"]["summary"]
    assert s.startswith("Needs more information: C2 not met.") and "Code check on C2" in s and "5.0 weeks" in s
    assert "Missing: Documentation of conservative therapy" in s and "Summary for the clinician" not in s


def test_model_summary_is_kept_when_code_changed_nothing():
    llm.set_client(FakeClient([[("search_chart", {"resource_type": "Condition", "query": ""})]],
                              crit({"C1": "met", "C2": "insufficient_evidence", "C3": "met", "C4": "not_met",
                                    "C5": "met"}, {"C1": ["cond-002-1"], "C3": ["search-1"], "C5": ["search-1"]})))
    out = start_run(build_graph(), "case_002")
    assert out["packet"]["summary"] == "Summary for the clinician."


def test_a_long_note_reaches_the_model_whole():
    # Week 3 change 3: case_036's only post-therapy update is the last paragraph of a ~9,000-character note.
    llm.set_client(FakeClient([[("search_chart", {"resource_type": "DocumentReference", "query": ""})],
                               [("read_note", {"note_id": "note-036-2"})]],
                              crit({"C1": "met", "C2": "met", "C3": "met", "C4": "not_met", "C5": "met"})))
    client = llm.get_client()
    start_run(build_graph(), "case_036")
    tool_msgs = [m["content"] for c in client.calls for m in c["messages"] if m.get("role") == "tool"]
    evaluate_prompt = next(c for c in client.calls if "Assess each criterion" in c["messages"][0]["content"])
    assert any("walking distance is down to 200 metres" in t for t in tool_msgs)
    assert "walking distance is down to 200 metres" in evaluate_prompt["messages"][1]["content"]


def test_invalid_json_gets_one_repair_then_fallback():
    llm.set_client(FakeClient([], "not json at all"))
    out = start_run(build_graph(), "case_001")
    trace = read_trace(out["run_id"])
    assert sum(1 for r in trace if r["type"] == "guardrail" and r["node"] == "evaluate") == 2
    assert out["packet"]["status"] == "needs_more_info"


def test_step_limit_is_enforced(monkeypatch):
    monkeypatch.setenv("MAX_STEPS", "3")
    forever = [[("search_chart", {"resource_type": "Note", "query": "x"})]] * 20
    llm.set_client(FakeClient(forever, crit({"C1": "met", "C2": "met", "C3": "met", "C4": "not_met", "C5": "met"},
                                            {})))
    out = start_run(build_graph(), "case_001")
    assert out["packet"]["evidence_steps"] == 3 and out["packet"]["evidence_incomplete"]
    assert out["paused_at_clinician_review"]


def test_wording_check_catches_approval_language():
    packet = {"status": "ready_to_submit", "summary": "Likely to be approved.", "criteria": [], "missing_items": []}
    res = check_case({"expected_status": "ready_to_submit"}, packet, [], True)
    assert not res["checks"]["wording"]


def test_raw_loop_runs_tools_and_validates(monkeypatch):
    from types import SimpleNamespace as NS
    import json as _json
    from priorauth import raw_loop

    answer = {"status": "needs_more_info", "missing_items": ["physio visits"], "summary": "s",
              "criteria": [{"id": f"C{i}", "status": "met", "rationale": "r", "evidence_ids": []} for i in range(1, 6)]}
    script = [
        [("get_policy_criteria", {"service": "lumbar_mri", "insurer": "insurer_a"})],
        [("search_record", {"case_id": "case_002", "resource_type": "Procedure", "query": "physical therapy"})],
    ]

    class RawFake(FakeClient):
        def _create(self, **kwargs):
            self.calls.append(kwargs)
            if self.gather_turns:
                from fake_llm import _resp
                return _resp(tool_calls=self.gather_turns.pop(0))
            from fake_llm import _resp
            return _resp("```json\n" + _json.dumps(answer) + "\n```")

    llm.set_client(RawFake(script, {}))
    out = raw_loop.run("case_002")
    assert not out["incomplete"] and out["output"]["status"] == "needs_more_info"
    trace = read_trace(out["run_id"])
    assert [r["tool"] for r in trace if r["type"] == "tool_call"] == ["get_policy_criteria", "search_record"]


def test_c3_not_met_without_therapy_is_missing_info_not_route():
    s, reason, missing = decide_status(_results({"C1": "met", "C2": "not_met", "C3": "not_met", "C4": "not_met",
                                                 "C5": "met"}), insurer_criteria("insurer_a"))
    assert s == "needs_more_info" and "physio_documentation" in [m["code"] for m in missing]


def test_c3_not_met_after_therapy_routes():
    s, _, _ = decide_status(_results({"C1": "met", "C2": "met", "C3": "not_met", "C4": "not_met", "C5": "met"}),
                            insurer_criteria("insurer_a"))
    assert s == "route_to_clinician"


def test_duplicate_tool_call_is_not_rerun():
    same = ("search_chart", {"resource_type": "Observation", "query": "pain"})
    llm.set_client(FakeClient([[same], [same]], crit({"C1": "met", "C2": "met", "C3": "met", "C4": "not_met",
                                                      "C5": "met"})))
    out = start_run(build_graph(), "case_014")
    trace = read_trace(out["run_id"])
    assert sum(1 for r in trace if r["type"] == "tool_call") == 1
    assert any(r["type"] == "guardrail" and "Duplicate" in r["message"] for r in trace)


# ---------------------------------------------------------------- week 2: cost and failure categories

def test_cost_uses_cached_and_output_prices(monkeypatch):
    from priorauth.config import get_settings
    monkeypatch.setenv("MODEL_NAME", "gpt-4.1")
    s = get_settings()
    # 1M input of which 400k cached, 100k output: 0.6*2.00 + 0.4*0.50 + 0.1*8.00 = 2.20
    assert s.cost_usd(1_000_000, 100_000, cached=400_000) == 2.2
    monkeypatch.setenv("MODEL_NAME", "some-unpriced-model")
    assert get_settings().cost_usd(1000, 100) is None  # unknown price is null, never 0
    monkeypatch.setenv("PRICE_IN_PER_MTOK", "1")
    monkeypatch.setenv("PRICE_OUT_PER_MTOK", "2")
    assert get_settings().cost_usd(1_000_000, 1_000_000) == 3.0


def test_trace_carries_cost_per_call_and_run_total(monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "gpt-4.1")
    llm.set_client(FakeClient([[("search_chart", {"resource_type": "Procedure", "query": "physio"})]],
                              crit({"C1": "met", "C2": "met", "C3": "met", "C4": "not_met", "C5": "met"},
                                   {k: ["search-1"] for k in ("C1", "C2", "C3", "C5")})))
    out = start_run(build_graph(), "case_001")
    calls = [r for r in read_trace(out["run_id"]) if r["type"] == "model_call"]
    assert calls and all(isinstance(r["cost_usd"], float) and r["cost_usd"] > 0 for r in calls)
    assert out["totals"]["cost_usd"] == round(sum(r["cost_usd"] for r in calls), 6)


def test_failure_categories():
    from priorauth.evaluation import categorize
    exp = {"expected_status": "needs_more_info", "must_call": ["count_weeks"], "must_not_call": []}
    ok = {k: True for k in ("schema", "status", "flags", "path", "pause", "wording")}
    assert categorize(exp, {}, [], ok) == []
    assert categorize(exp, None, [], ok, error="RateLimitError") == ["harness_error"]
    looped = [{"type": "guardrail", "message": "Step limit (10) reached; evidence marked incomplete"}]
    assert categorize(exp, {"evidence_incomplete": True}, looped, {**ok, "pause": False}) == ["looped"]
    trace = [{"type": "tool_call", "tool": "search_chart"}]
    assert "wrong_tool" in categorize(exp, {}, trace, {**ok, "path": False})
    assert categorize(exp, {"criteria": []}, trace, {**ok, "status": False}) == ["misjudged_evidence"]
    ready = {**exp, "expected_status": "ready_to_submit", "must_call": []}
    pk = {"criteria": [{"status": "insufficient_evidence"}]}
    assert categorize(ready, pk, trace, {**ok, "status": False}) == ["gave_up_early"]
