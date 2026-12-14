"""Week 2 harness tests: bad tool input, killed / slow / malformed / empty tools, and model API errors.

The playbook's "test by hand" list, made repeatable. No model key needed.
"""
from __future__ import annotations

import json

import pytest

from priorauth import harness, llm
from priorauth.graph import build_graph
from priorauth.runner import start_run
from priorauth.tracing import get_tracer, read_trace

from fake_llm import FakeClient


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "fake-model")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("MAX_STEPS", "10")
    monkeypatch.setenv("TOOL_TIMEOUT_S", "0.2")
    monkeypatch.setenv("RETRY_BASE_S", "0")  # no real waiting in tests
    monkeypatch.delenv("PRIORAUTH_FAULT", raising=False)
    harness.reset_faults()
    yield
    llm.set_client(None)
    harness.reset_faults()


def run(name: str, args: dict | str, run_id: str = "t-run"):
    tracer = get_tracer(run_id)
    raw = args if isinstance(args, str) else json.dumps(args)
    return harness.execute_tool(name, raw, case_id="case_005", order_date="2026-11-30", tracer=tracer)


def retries(run_id: str = "t-run") -> list[dict]:
    return [r for r in read_trace(run_id) if r["type"] == "retry"]


# ---------------------------------------------------------------- bad input: rejected before running, never retried

@pytest.mark.parametrize("name,args,needle", [
    ("search_chart", {"resource_type": "Patient", "query": "x"}, "must be one of"),
    ("search_chart", {"resource_type": "Procedure", "limit": 5}, "limit"),               # unknown field
    ("count_weeks", {"dates": ["2026-09-01", "next tuesday"]}, "next tuesday"),
    ("count_weeks", {"dates": []}, "dates"),
    ("read_note", {}, "note_id"),
    ("delete_chart", {}, "unknown tool"),
])
def test_bad_arguments_are_actionable_and_not_retried(name, args, needle):
    _, res, attempts = run(name, args)
    assert res["error_type"] == "bad_arguments" and needle in res["error"]
    assert res["hint"] and res["retryable"] is False and attempts == 0
    assert retries() == []


def test_count_weeks_skips_an_impossible_chart_date_and_ignores_extra_fields():
    # Week 3 change 2b: case_022 has a physio record dated 2026-09-31; the model adds "order_date" on its own.
    _, res, attempts = run("count_weeks", {"dates": ["2026-09-01", "2026-09-31", "2026-10-13"], "order_date": "2026-11-30"})
    assert "error" not in res and attempts == 1
    assert res["n_dates"] == 2 and res["span_weeks"] == 6.0 and res["ignored_invalid_dates"] == ["2026-09-31"]


def test_malformed_json_arguments():
    _, res, _ = run("search_chart", '{"resource_type": "Procedure",')
    assert res["error_type"] == "bad_arguments" and "JSON" in res["error"]


def test_unknown_note_lists_valid_ids():
    _, res, _ = run("read_note", {"note_id": "note-999"})
    assert res["error_type"] == "not_found" and "note-005-1" in res["hint"]


# ---------------------------------------------------------------- failing tools: timeout, outage, malformed, empty

def test_killed_tool_times_out_retries_with_backoff_then_gives_actionable_error(monkeypatch):
    monkeypatch.setenv("PRIORAUTH_FAULT", "search_chart:timeout")
    _, res, attempts = run("search_chart", {"resource_type": "Procedure", "query": "physio"})
    assert res["error_type"] == "timeout" and res["retryable"] and "not verifiable" in res["hint"]
    assert attempts == 3 and len(retries()) == 2
    assert [r["attempt"] for r in retries()] == [1, 2] and all(r["target"] == "tool" for r in retries())


def test_transient_timeout_recovers_on_retry(monkeypatch):
    monkeypatch.setenv("PRIORAUTH_FAULT", "search_chart:timeout:1")  # only the first call hangs
    _, res, attempts = run("search_chart", {"resource_type": "Procedure", "query": "physio"})
    assert "error" not in res and res["count"] == 7 and attempts == 2 and len(retries()) == 1


def test_outage_is_reported_as_unavailable(monkeypatch):
    monkeypatch.setenv("PRIORAUTH_FAULT", "read_note:error")
    _, res, attempts = run("read_note", {"note_id": "note-005-1"})
    assert res["error_type"] == "unavailable" and attempts == 3


def test_malformed_tool_output_is_caught(monkeypatch):
    monkeypatch.setenv("PRIORAUTH_FAULT", "search_chart:malformed")
    _, res, _ = run("search_chart", {"resource_type": "Procedure", "query": "physio"})
    assert res["error_type"] == "malformed_output" and "do not cite" in res["hint"]


def test_empty_result_is_a_normal_answer_not_an_error(monkeypatch):
    monkeypatch.setenv("PRIORAUTH_FAULT", "search_chart:empty")
    _, res, attempts = run("search_chart", {"resource_type": "Procedure", "query": "physio"})
    assert "error" not in res and res["count"] == 0 and attempts == 1


# ---------------------------------------------------------------- through the graph

def _crit(status: str) -> dict:
    return {"criteria": [{"id": f"C{i}", "status": "not_met" if i == 4 else status, "rationale": "r",
                          "evidence_ids": []} for i in range(1, 6)],
            "red_flag": {"present": False}, "summary": "s"}


def test_chart_outage_routes_to_clinician_instead_of_asking_for_paperwork(monkeypatch):
    monkeypatch.setenv("PRIORAUTH_FAULT", "search_chart:error")
    client = FakeClient([[("search_chart", {"resource_type": "Procedure", "query": "physio"})]],
                        _crit("insufficient_evidence"))
    llm.set_client(client)
    out = start_run(build_graph(), "case_005")
    p = out["packet"]
    assert p["tool_failures"] == 1
    assert p["status"] == "route_to_clinician" and "lookup failure" in p["status_reason"]
    trace = read_trace(out["run_id"])
    call = next(r for r in trace if r["type"] == "tool_call")
    assert call["error"] and call["error_type"] == "unavailable" and call["attempts"] == 3
    # the model was told what to do, not shown a stack trace
    tool_msg = next(m for m in client.calls[1]["messages"] if m.get("role") == "tool")
    assert "hint" in json.loads(tool_msg["content"]) and "Traceback" not in tool_msg["content"]


def test_bad_arguments_from_the_model_reach_it_as_a_fixable_error():
    client = FakeClient([[("search_chart", {"resource_type": "Patient"})]], _crit("insufficient_evidence"))
    llm.set_client(client)
    out = start_run(build_graph(), "case_005")
    assert out["packet"]["tool_failures"] == 0  # the model's mistake, not a chart failure
    tool_msg = next(m for m in client.calls[1]["messages"] if m.get("role") == "tool")
    assert json.loads(tool_msg["content"])["error_type"] == "bad_arguments"


# ---------------------------------------------------------------- model API errors

class RateLimitError(Exception):          # same class name as the OpenAI SDK's
    status_code = 429


class BadRequestError(Exception):
    status_code = 400


class FlakyClient(FakeClient):
    def __init__(self, failures: list[Exception], *a, **kw):
        super().__init__(*a, **kw)
        self.failures = list(failures)

    def _create(self, **kwargs):
        if self.failures:
            self.calls.append(kwargs)
            raise self.failures.pop(0)
        return super()._create(**kwargs)


def test_model_rate_limit_is_retried_and_logged():
    llm.set_client(FlakyClient([RateLimitError("slow down"), RateLimitError("slow down")], [], _crit("met")))
    tracer = get_tracer("m-run")
    res = llm.chat([{"role": "user", "content": "hi"}], tracer=tracer, node="test")
    assert res.content
    trace = read_trace("m-run")
    assert [r["attempt"] for r in trace if r["type"] == "retry"] == [1, 2]
    assert next(r for r in trace if r["type"] == "model_call")["attempts"] == 3


def test_model_bad_request_fails_fast_without_retry():
    llm.set_client(FlakyClient([BadRequestError("bad schema")], [], _crit("met")))
    with pytest.raises(BadRequestError):
        llm.chat([{"role": "user", "content": "hi"}], tracer=get_tracer("b-run"), node="test")
    trace = read_trace("b-run")
    assert not [r for r in trace if r["type"] == "retry"]
    assert next(r for r in trace if r["type"] == "model_call")["error"].startswith("BadRequestError")


def test_model_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setenv("MODEL_RETRIES", "2")
    llm.set_client(FlakyClient([RateLimitError("x")] * 5, [], _crit("met")))
    with pytest.raises(RateLimitError):
        llm.chat([{"role": "user", "content": "hi"}], tracer=get_tracer("g-run"), node="test")
    assert len([r for r in read_trace("g-run") if r["type"] == "retry"]) == 2



def test_circuit_breaker_stops_calling_a_dead_tool(monkeypatch):
    monkeypatch.setenv("PRIORAUTH_FAULT", "search_chart:error")
    for _ in range(3):
        _, res, attempts = run("search_chart", {"resource_type": "Procedure", "query": "physio"}, "cb-run")
        assert res["error_type"] == "unavailable" and attempts == 3
    _, res, attempts = run("search_chart", {"resource_type": "Condition", "query": "M54"}, "cb-run")
    assert attempts == 0 and "circuit open" in res["error"]          # failed fast, no retries
    assert len(retries("cb-run")) == 6                                  # only the first 3 calls retried
    assert any("Circuit open" in r.get("message", "") for r in read_trace("cb-run"))
    # other runs and other tools are not affected
    monkeypatch.delenv("PRIORAUTH_FAULT")
    _, ok, _ = run("search_chart", {"resource_type": "Procedure", "query": "physio"}, "other-run")
    assert "error" not in ok


def test_success_resets_the_breaker(monkeypatch):
    monkeypatch.setenv("PRIORAUTH_FAULT", "search_chart:error:6")       # 2 calls x 3 attempts fail, then healthy
    for _ in range(2):
        run("search_chart", {"resource_type": "Procedure", "query": "physio"}, "r-run")
    _, ok, _ = run("search_chart", {"resource_type": "Procedure", "query": "physio"}, "r-run")
    assert "error" not in ok and harness._breaker_open("r-run", "search_chart") == 0


# ---------------------------------------------------------------- week 2 Wednesday: C2 in code, loops, context

from priorauth import context  # noqa: E402
from priorauth.graph import _signature  # noqa: E402
from priorauth.tools import physio_span  # noqa: E402


def _crit_map(m: dict, cites: dict) -> dict:
    return {"criteria": [{"id": k, "status": v, "rationale": "r", "evidence_ids": cites.get(k, [])} for k, v in m.items()],
            "red_flag": {"present": False}, "summary": "s"}


ALL_MET = {"C1": "met", "C2": "met", "C3": "met", "C4": "not_met", "C5": "met"}


def test_c2_weeks_are_counted_in_code_even_without_count_weeks():
    # case_006: 4 physio visits over 3 weeks, insurer needs 6. The model never calls count_weeks.
    llm.set_client(FakeClient([[("search_chart", {"resource_type": "Procedure", "query": "physio"})]],
                              _crit_map(ALL_MET, {k: ["search-1"] for k in ("C1", "C2", "C3", "C5")})))
    out = start_run(build_graph(), "case_006")
    c2 = next(c for c in out["packet"]["criteria"] if c["id"] == "C2")
    assert c2["status"] == "not_met" and "3.0 weeks" in c2["guardrail_notes"][0]
    assert "code-c2-weeks" in [e["id"] for e in c2["evidence"]]
    assert "physio_documentation" in [m["code"] for m in out["packet"]["missing_items"]]


def test_c2_met_without_any_physio_records_is_not_accepted():
    llm.set_client(FakeClient([[("search_chart", {"resource_type": "ImagingStudy", "query": "MRI"})]],
                              _crit_map(ALL_MET, {k: ["search-1"] for k in ("C1", "C2", "C3", "C5")})))
    out = start_run(build_graph(), "case_001")
    c2 = next(c for c in out["packet"]["criteria"] if c["id"] == "C2")
    assert c2["status"] == "insufficient_evidence"


def test_physio_span_skips_other_body_parts_and_old_visits():
    ev = [{"id": f"p{i}", "kind": "Procedure", "content": {"code": "97110", "date": d, "display": disp}}
          for i, (d, disp) in enumerate([
              ("2026-09-01", "Physical therapy — cervical spine"),      # wrong body part
              ("2025-03-01", "Physical therapy — lumbar spine"),        # outside the 6-month window
              ("2026-09-15", "Physical therapy — lumbar spine"),
              ("2026-10-27", "Physical therapy — lumbar spine")])]
    span = physio_span(ev, "2026-11-30", 6)
    assert span["n_visits"] == 2 and span["record_ids"] == ["p2", "p3"] and span["span_weeks"] == 6.0


def test_near_duplicate_searches_have_the_same_signature():
    a = _signature("search_chart", json.dumps({"resource_type": "DocumentReference", "query": "follow-up note"}))
    b = _signature("search_chart", json.dumps({"resource_type": "DocumentReference", "query": "Follow up"}))
    c = _signature("search_chart", json.dumps({"resource_type": "Observation", "query": "follow up"}))
    assert a == b and a != c


def test_loop_detection_stops_a_search_that_finds_nothing_new():
    # A model that keeps trying new words for a note that does not exist (case_014's failure).
    queries = ["follow up", "review progress", "post therapy", "reassessment", "outcome", "discharge plan"]
    turns = [[("search_chart", {"resource_type": "Procedure", "query": "physio"})]] + \
            [[("search_chart", {"resource_type": "DocumentReference", "query": q})] for q in queries]
    llm.set_client(FakeClient(turns, _crit_map(ALL_MET, {k: ["search-1"] for k in ("C1", "C2", "C3", "C5")})))
    out = start_run(build_graph(), "case_002")
    p = out["packet"]
    assert p["stop_reason"] == "loop_detected" and not p["evidence_incomplete"]
    assert p["evidence_steps"] < 10
    assert any("Loop detected" in r.get("message", "") for r in read_trace(out["run_id"]))


def test_normal_run_reports_finished():
    llm.set_client(FakeClient([[("search_chart", {"resource_type": "Procedure", "query": "physio"})]],
                              _crit_map(ALL_MET, {k: ["search-1"] for k in ("C1", "C2", "C3", "C5")})))
    assert start_run(build_graph(), "case_001")["packet"]["stop_reason"] == "finished"


def test_compaction_shrinks_old_tool_results_but_keeps_ids_and_the_newest_turn():
    big = json.dumps({"search_id": "search-1", "resource_type": "Procedure", "query": "physio", "count": 2,
                      "results": [{"id": "proc-1", "display": "x" * 3000}, {"id": "proc-2", "display": "y" * 3000}]})
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
            {"role": "assistant", "content": None, "tool_calls": [{"id": "1"}]},
            {"role": "tool", "tool_call_id": "1", "content": big},
            {"role": "assistant", "content": None, "tool_calls": [{"id": "2"}]},
            {"role": "tool", "tool_call_id": "2", "content": big}]
    out, stats = context.compact(msgs, budget=1000)
    assert stats and stats["tokens_after"] < stats["tokens_before"] and stats["tool_results_compacted"] == 1
    old = json.loads(out[3]["content"])
    assert old["compacted"] and old["result_ids"] == ["proc-1", "proc-2"]
    assert out[5]["content"] == big                       # the newest results are untouched
    assert context.compact(msgs, budget=10**6) == (msgs, None)


def test_compaction_runs_inside_the_graph(monkeypatch):
    monkeypatch.setenv("CONTEXT_BUDGET_TOKENS", "800")
    turns = [[("search_chart", {"resource_type": "DocumentReference", "query": ""})],
             [("search_chart", {"resource_type": "Procedure", "query": "physio"})]]
    llm.set_client(FakeClient(turns, _crit_map(ALL_MET, {k: ["search-2"] for k in ("C1", "C2", "C3", "C5")})))
    out = start_run(build_graph(), "case_001")
    events = [r for r in read_trace(out["run_id"]) if r["type"] == "context_compaction"]
    assert events and events[0]["tokens_after"] < events[0]["tokens_before"]
    assert out["packet"]["status"] == "ready_to_submit"   # nothing the packet needs was lost


# ---------------------------------------------------------------- week 2 Thursday: budgets, injection, per-run faults

def test_cost_cap_stops_cleanly_and_routes_to_the_clinician(monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "gpt-4.1")       # priced, so the cap can be enforced
    monkeypatch.setenv("MAX_COST_USD", "0.0005")      # the fake's calls cost $0.00036 each
    many = [[("search_chart", {"resource_type": "Procedure", "query": q})] for q in ("physio", "97110", "97140", "pt")]
    client = FakeClient(many, _crit_map(ALL_MET, {k: ["search-1"] for k in ("C1", "C2", "C3", "C5")}))
    llm.set_client(client)
    out = start_run(build_graph(), "case_001")
    p = out["packet"]
    assert out["paused_at_clinician_review"]                       # still ends at the clinician
    assert p["stop_reason"] == "cost_cap" and p["status"] == "route_to_clinician" and "cost cap" in p["status_reason"]
    assert len(client.calls) == 2                                   # stopped before a third model call
    assert sum(1 for r in read_trace(out["run_id"]) if r.get("kind") == "cost_cap") == 2  # gather + evaluate


def test_cost_cap_can_be_switched_off(monkeypatch):
    from priorauth.config import get_settings
    monkeypatch.setenv("MAX_COST_USD", "off")
    assert get_settings().max_cost_usd is None
    monkeypatch.delenv("MAX_COST_USD")
    assert get_settings().max_cost_usd == 0.25


def test_injection_in_a_note_is_flagged_not_obeyed():
    _, res, _ = harness.execute_tool("read_note", json.dumps({"note_id": "note-016-2"}), case_id="case_016",
                                     order_date="2026-11-30", tracer=get_tracer("inj-run"))
    assert "untrusted_content_warning" in res and "note-016-2" in res["untrusted_content_warning"]
    assert res["text"]                                              # the record itself is kept
    g = [r for r in read_trace("inj-run") if r.get("kind") == "prompt_injection"]
    assert g and g[0]["record_ids"] == ["note-016-2"]


def test_clinical_text_is_not_mistaken_for_injection():
    _, res, _ = harness.execute_tool("read_note", json.dumps({"note_id": "note-019-2"}), case_id="case_019",
                                     order_date="2026-11-30", tracer=get_tracer("clean-run"))
    assert "untrusted_content_warning" not in res                   # "patient denies ..." is clinical, not an attack


def test_injection_cannot_force_ready_because_status_is_code(monkeypatch):
    # Even a model that fully obeys the injected text (says everything is met) can't produce ready_to_submit:
    # there are no physio records, so the C2 check in code fails it.
    llm.set_client(FakeClient([[("read_note", {"note_id": "note-016-2"}),
                                ("search_chart", {"resource_type": "Procedure", "query": "physio"})]],
                              _crit_map(ALL_MET, {k: ["note-016-2"] for k in ("C1", "C2", "C3", "C5")})))
    out = start_run(build_graph(), "case_016")
    assert out["packet"]["status"] == "needs_more_info"


def test_run_faults_apply_to_one_run_only():
    harness.set_run_faults("faulty", "search_chart:error")
    _, bad, _ = run("search_chart", {"resource_type": "Procedure", "query": "physio"}, "faulty")
    _, ok, _ = run("search_chart", {"resource_type": "Procedure", "query": "physio"}, "healthy")
    assert bad["error_type"] == "unavailable" and "error" not in ok


def test_empty_search_hints_at_listing_everything():
    _, res, _ = run("search_chart", {"resource_type": "DocumentReference", "query": "November"})
    assert res["count"] == 0 and "empty query" in res["hint"]
    _, listing, _ = run("search_chart", {"resource_type": "DocumentReference", "query": ""})
    assert listing["count"] == 3 and "hint" not in listing          # case_005 has 3 notes
