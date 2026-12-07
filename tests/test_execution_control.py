"""Week 2 Day 3: tool-call limits, stock limit, run deadline, per-run result cache,
truncated model responses, execution summary, state isolation and eval --repeat.

Offline: HTTP is mocked (tools.*.requests.get), the model is a scripted FakeLLM or a mocked
OpenAI client. No live provider or model credits are used.
"""

import dataclasses
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import pytest
import requests

from agent.graph_agent import run_graph_agent
from agent.run_control import RunControl
from services.llm_service import LLMResponse, LLMService
from services.retry import RetryPolicy, deadline_scope, get_with_retries
from tests.conftest import fake_http_response
from tests.test_agent_loop import FakeLLM, respond_text, respond_tools, tool_call
from tests.test_graph_agent import history
from tools.tool_registry import FailedCallGuard, build_research_registry

MF_HTTP = "tools.mutual_fund_tools.requests.get"


class CountingHTTP:
    """Thread-safe mocked MFapi.in: search, history (102000, 103504) and an unknown code."""

    def __init__(self, fail_codes=()):
        self.calls = []
        self.fail_codes = set(fail_codes)
        self._lock = threading.Lock()

    def __call__(self, url, params=None, timeout=None):
        with self._lock:
            self.calls.append((url, (params or {}).get("q"), timeout))
        if url.endswith("/mf/search"):
            return fake_http_response(json_data=[{"schemeCode": 102000, "schemeName": f"Fund for {params['q']}"}])
        for code in self.fail_codes:
            if url.endswith(f"/mf/{code}"):
                raise requests.Timeout("slow")
        if url.endswith("/mf/102000") or url.endswith("/mf/103504"):
            return fake_http_response(json_data=history("HDFC Large Cap Fund", 1000.0, days=30))
        return fake_http_response(json_data={"meta": {}, "data": [], "status": "SUCCESS"})


def stock_ok(*args, **kwargs):
    series = {f"2026-09-{d:02d}": {"4. close": f"{1000 + d}.0"} for d in range(1, 29)}
    return fake_http_response(json_data={"Meta Data": {}, "Time Series (Daily)": series})


@pytest.fixture
def run(settings):
    def _run(llm, http=None, settings_override=None, **kwargs):
        s = settings_override or settings
        http = http or CountingHTTP()
        with patch(MF_HTTP, side_effect=http):
            result = run_graph_agent("q", settings=s, llm=llm, registry=build_research_registry(s), **kwargs)
        result.http = http
        return result
    return _run


def errors(result):
    return [t.result.get("error", {}).get("type") for t in result.trace.tool_calls]


def search(query, call_id):
    return tool_call("search_mutual_funds", {"query": query}, call_id)


# ====================== 1-3. Tool-call limits ======================

def test_tool_calls_per_turn_are_capped_and_every_call_gets_a_result(run, settings):
    s = dataclasses.replace(settings, max_tool_calls_per_turn=3)
    seen = {}

    def answer(messages):
        seen.update({m["tool_call_id"]: json.loads(m["content"]) for m in messages if m["role"] == "tool"})
        return respond_text("done")(messages)

    result = run(FakeLLM([respond_tools(*[search(f"q{i}", f"c{i}") for i in range(5)]), answer]), settings_override=s)
    assert len(result.http.calls) == 3
    assert len(seen) == 5  # nothing silently dropped: every tool_call_id got a tool message
    assert [seen[f"c{i}"]["ok"] for i in range(5)] == [True, True, True, False, False]
    limit_error = seen["c3"]["error"]
    assert limit_error["type"] == "tool_limit_exceeded" and limit_error["limit"] == "per_turn"
    assert limit_error["category"] == "guardrail" and limit_error["retryable"] is False
    execution = result.trace.execution
    assert execution["tool_calls"]["admitted"] == 3 and execution["tool_calls"]["rejected_limit"] == 2
    assert execution["tool_calls"]["per_turn"] == {"1": 3}
    limit_events = [e for e in result.trace.events if e["event"] == "tool_limit_reached"]
    assert [e["tool_call_id"] for e in limit_events] == ["c3", "c4"] and limit_events[0]["limit"] == "per_turn"


def test_per_turn_count_resets_each_turn(run, settings):
    s = dataclasses.replace(settings, max_tool_calls_per_turn=2)
    llm = FakeLLM([respond_tools(search("a", "1"), search("b", "2")),
                   respond_tools(search("c", "3"), search("d", "4")), respond_text("done")])
    result = run(llm, settings_override=s)
    assert all(t.status == "ok" for t in result.trace.tool_calls)
    assert result.trace.execution["tool_calls"]["per_turn"] == {"1": 2, "2": 2}


def test_tool_calls_per_run_are_capped(run, settings):
    s = dataclasses.replace(settings, max_tool_calls_per_run=4, max_tool_calls_per_turn=3)
    llm = FakeLLM([respond_tools(search("a", "1"), search("b", "2"), search("c", "3")),
                   respond_tools(search("d", "4"), search("e", "5"), search("f", "6")),
                   respond_text("done with partial data")])
    result = run(llm, settings_override=s)
    assert len(result.http.calls) == 4
    assert errors(result)[4:] == ["tool_limit_exceeded", "tool_limit_exceeded"]
    assert result.trace.tool_calls[4].result["error"]["limit"] == "per_run"
    assert result.status == "completed"


def test_validation_failures_do_not_count_against_limits(run, settings):
    s = dataclasses.replace(settings, max_tool_calls_per_turn=2)
    llm = FakeLLM([respond_tools(search("", "bad1"), tool_call("nope", {}, "bad2"), search("a", "ok1"),
                                 search("b", "ok2")), respond_text("done")])
    result = run(llm, settings_override=s)
    assert errors(result) == ["invalid_arguments", "unknown_tool", None, None]
    calls = result.trace.execution["tool_calls"]
    assert calls["admitted"] == 2 and calls["rejected_validation"] == 2 and calls["rejected_limit"] == 0


def test_stock_calls_have_their_own_limit(settings):
    s = dataclasses.replace(settings, alpha_vantage_api_key="k", max_stock_calls_per_run=2)
    llm = FakeLLM([respond_tools(
        tool_call("get_stock_history", {"symbol": "RELIANCE.BSE", "period": "1m"}, "s1"),
        tool_call("get_stock_history", {"symbol": "TCS.BSE", "period": "1m"}, "s2"),
        tool_call("get_stock_history", {"symbol": "INFY.BSE", "period": "1m"}, "s3"),
        search("HDFC", "m1"),  # mutual fund tools are not affected by the stock limit
    ), respond_text("done")])
    mf, stock_urls = CountingHTTP(), []

    def router(url, params=None, timeout=None):  # both tools share the one requests.get
        if url.endswith("/query"):
            stock_urls.append(params["symbol"])
            return stock_ok()
        return mf(url, params, timeout)

    with patch(MF_HTTP, side_effect=router):
        result = run_graph_agent("q", settings=s, llm=llm, registry=build_research_registry(s))
    assert stock_urls == ["RELIANCE.BSE", "TCS.BSE"] and len(mf.calls) == 1
    assert errors(result) == [None, None, "stock_limit_exceeded", None]
    assert result.trace.tool_calls[2].result["error"]["limit"] == "stock_per_run"
    assert result.trace.execution["tool_calls"]["stock_calls"] == 2


# ====================== 4-5. Run deadline ======================

def slow(step, seconds):
    def _slow(messages):
        time.sleep(seconds)
        return step(messages)
    return _slow


def test_run_deadline_stops_before_next_model_call_and_saves_trace(run, settings):
    s = dataclasses.replace(settings, agent_run_timeout_seconds=1.3)
    # First model call takes 0.5 s; after the tools less than 1 s (MIN_SECONDS_TO_START) is left.
    llm = FakeLLM([slow(respond_tools(search("HDFC", "a")), 0.5), respond_text("never reached")])
    result = run(llm, settings_override=s)
    assert result.status == "timeout"
    assert len(llm.steps) == 1  # the second model call was never made
    assert result.trace.failure["type"] == "run_deadline_exceeded" and result.trace.failure["category"] == "timeout"
    assert "No financial figures" in result.final_answer
    assert result.trace.execution["deadline_exceeded"] is True
    saved = json.loads((s.trace_dir / f"{result.trace.run_id}.json").read_text())
    assert saved["status"] == "timeout" and saved["summary"]["execution"]["final_status"] == "timeout"


def test_tools_after_the_deadline_are_not_executed(run, settings):
    s = dataclasses.replace(settings, agent_run_timeout_seconds=1.2)
    llm = FakeLLM([slow(respond_tools(search("a", "1"), search("b", "2")), 0.4), respond_text("unused")])
    result = run(llm, settings_override=s)
    assert result.http.calls == []  # both calls refused: less than 1 s left when the tools started
    assert errors(result) == ["run_deadline_exceeded", "run_deadline_exceeded"]
    assert result.trace.execution["tool_calls"]["rejected_deadline"] == 2
    assert any(e["event"] == "run_deadline_exceeded" and e["where"] == "before_tool_call" for e in result.trace.events)


def test_model_call_receives_remaining_time_as_timeout(run, settings):
    received = []

    class TimedLLM:
        def chat(self, messages, tools=None, timeout=None):
            received.append(timeout)
            return LLMResponse(content="hi", finish_reason="stop", latency_ms=1)

    run(TimedLLM(), settings_override=dataclasses.replace(settings, agent_run_timeout_seconds=30))
    assert received and 0 < received[0] <= 30


def test_llm_service_applies_a_shorter_per_request_timeout(settings):
    client = MagicMock()
    message = MagicMock(content="hi", tool_calls=None)
    client.chat.completions.create.return_value = MagicMock(choices=[MagicMock(message=message, finish_reason="stop")],
                                                            usage=None)
    service = LLMService(settings, client=client)
    service.chat([], timeout=2.5)
    assert client.chat.completions.create.call_args.kwargs["timeout"].read == 2.5
    service.chat([], timeout=999)  # longer than LLM_TIMEOUT_SECONDS: the client default applies
    assert "timeout" not in client.chat.completions.create.call_args.kwargs


def test_http_attempts_respect_the_run_deadline():
    with patch("services.retry.requests.get", side_effect=lambda *a, **k: fake_http_response(json_data={})) as get:
        with deadline_scope(time.monotonic() + 3):
            get_with_retries("https://x.test", params=None, timeout=10, policy=RetryPolicy(), provider="T")
        assert get.call_args.kwargs["timeout"] <= 3  # shortened from 10 s to the time left
        with deadline_scope(time.monotonic() + 0.1):
            outcome = get_with_retries("https://x.test", params=None, timeout=10, policy=RetryPolicy(), provider="T")
    assert get.call_count == 1  # the second request never started
    assert outcome.error_type == "run_deadline_exceeded"
    assert outcome.attempts[0]["decision"] == "give_up_deadline"


def test_no_retry_sleep_past_the_deadline():
    sleeps = []
    with patch("services.retry.requests.get", side_effect=requests.Timeout()):
        with deadline_scope(time.monotonic() + 1.0):
            outcome = get_with_retries("https://x.test", params=None, timeout=10,
                                       policy=RetryPolicy(max_retries=3, base_delay=2, jitter=False),
                                       provider="T", sleep=sleeps.append)
    assert sleeps == [] and outcome.attempts[0]["decision"] == "give_up_deadline"


# ====================== 6-10. Per-run cache of successful results ======================

def test_identical_successful_call_is_served_from_cache(run):
    llm = FakeLLM([respond_tools(search("HDFC", "a")), respond_tools(search("  HDFC ", "b")), respond_text("done")])
    result = run(llm)
    assert len(result.http.calls) == 1  # first call ran the tool; the repeat (same after trimming) did not
    first, second = result.trace.tool_calls
    assert (first.cache, second.cache) == ("miss", "hit")
    assert second.result["cached"] is True and second.result["data"] == first.result["data"]
    assert result.trace.execution["cache"] == {"hits": 1, "misses": 1}
    cache_events = [e["result"] for e in result.trace.events if e["event"] == "tool_cache"]
    assert cache_events == ["miss", "hit"]


def test_different_arguments_execute_again(run):
    llm = FakeLLM([respond_tools(search("HDFC", "a"), search("SBI", "b"),
                                 tool_call("get_mutual_fund_nav", {"scheme_code": 102000}, "c"),
                                 tool_call("get_mutual_fund_nav", {"scheme_code": 102000, "period": "1m"}, "d")),
                   respond_text("done")])
    result = run(llm)
    assert len(result.http.calls) == 4
    assert [t.cache for t in result.trace.tool_calls] == ["miss"] * 4


def test_failed_results_are_not_cached(run):
    http = CountingHTTP(fail_codes={103504})
    llm = FakeLLM([respond_tools(tool_call("get_mutual_fund_nav", {"scheme_code": 103504}, "a")),
                   respond_tools(tool_call("get_mutual_fund_nav", {"scheme_code": 103504}, "b")),
                   respond_text("MFapi.in timed out.")])
    result = run(llm, http=http)
    assert errors(result) == ["timeout", "timeout"]
    assert [t.cache for t in result.trace.tool_calls] == ["miss", "miss"]
    assert len(http.calls) == 4  # both calls really ran (2 attempts each); nothing served from cache


def test_separate_runs_do_not_share_cached_results(settings):
    registry = build_research_registry(settings)  # even with one shared registry instance
    http = CountingHTTP()
    with patch(MF_HTTP, side_effect=http):
        for _ in range(2):
            result = run_graph_agent("q", settings=settings, registry=registry,
                                     llm=FakeLLM([respond_tools(search("HDFC", "a")), respond_text("done")]))
            assert result.trace.tool_calls[0].cache == "miss"
    assert len(http.calls) == 2


def test_cache_cannot_bypass_validation_or_limits(run, settings):
    # 3 identical searches: loop detection (added later, default 2) is raised so this tests only cache vs limits
    s = dataclasses.replace(settings, max_tool_calls_per_run=2, max_identical_tool_calls=5)
    llm = FakeLLM([respond_tools(search("HDFC", "a")),
                   respond_tools(tool_call("search_mutual_funds", {"query": "HDFC", "extra": 1}, "b"),
                                 search("HDFC", "c"), search("HDFC", "d")),
                   respond_text("done")])
    result = run(llm, settings_override=s)
    assert errors(result) == [None, "invalid_arguments", None, "tool_limit_exceeded"]
    assert [t.cache for t in result.trace.tool_calls] == ["miss", "not_used", "hit", "not_used"]
    assert len(result.http.calls) == 1


def test_cached_result_cannot_be_mutated_by_a_caller():
    control = RunControl(run_id="r", timeout_seconds=60, max_tool_calls_per_turn=5, max_tool_calls_per_run=5,
                         max_stock_calls_per_run=1)
    control.cache_put("t", {"a": 1}, {"ok": True, "data": {"nav": "1.0"}})
    first = control.cache_get("t", {"a": 1})
    first["data"]["nav"] = "999"
    assert control.cache_get("t", {"a": 1})["data"]["nav"] == "1.0"
    control.cache_put("t", {"a": 2}, {"ok": False, "error": {"type": "timeout"}})
    assert control.cache_get("t", {"a": 2}) is None


def test_cache_key_is_deterministic():
    assert RunControl.cache_key("t", {"b": 2, "a": "x"}) == RunControl.cache_key("t", {"a": "x", "b": 2})
    assert RunControl.cache_key("t", {"a": 1}) != RunControl.cache_key("u", {"a": 1})


# ====================== 11-13. Model finish reasons ======================

def test_normal_completed_response(run):
    result = run(FakeLLM([respond_text("A mutual fund pools money.")]))
    assert result.status == "completed" and result.final_answer == "A mutual fund pools money."
    assert result.trace.model_calls[0].finish_reason == "stop"
    assert not any(e["event"].startswith("model_response_incomplete") for e in result.trace.events)


def test_truncated_answer_is_not_presented(run):
    truncated = lambda m: LLMResponse(content="The latest NAV of HDFC Large Cap is 1,2", finish_reason="length",
                                      latency_ms=1)
    result = run(FakeLLM([truncated]))
    assert result.status == "incomplete_response"
    assert "1,2" not in result.final_answer and "cut off" in result.final_answer
    assert result.trace.failure == {"category": "model", "type": "truncated_response", "message": "finish_reason=length"}
    event = next(e for e in result.trace.events if e["event"] == "model_response_incomplete")
    assert event["finish_reason"] == "length" and event["has_tool_calls"] is False
    assert result.trace.model_calls[0].finish_reason == "length"


def test_truncated_answer_after_tool_call(run):
    truncated = lambda m: LLMResponse(content="HDFC Large Cap returned 12.", finish_reason="length", latency_ms=1)
    result = run(FakeLLM([respond_tools(search("HDFC", "a")), truncated]))
    assert result.status == "incomplete_response"
    assert result.trace.tool_calls[0].status == "ok"  # the data was fetched, but the answer is withheld
    assert "returned 12" not in result.final_answer


def test_content_filter_is_also_incomplete(run):
    filtered = lambda m: LLMResponse(content="partial", finish_reason="content_filter", latency_ms=1)
    result = run(FakeLLM([filtered]))
    assert result.status == "incomplete_response" and result.trace.failure["type"] == "content_filtered"


def test_missing_finish_reason_is_accepted_but_traced(run):
    result = run(FakeLLM([lambda m: LLMResponse(content="Answer.", finish_reason=None, latency_ms=1)]))
    assert result.status == "completed"
    assert any(e["event"] == "finish_reason_missing" for e in result.trace.events)


def test_truncated_tool_call_turn_still_validates_arguments(run):
    bad = lambda m: LLMResponse(content=None, finish_reason="length", latency_ms=1, tool_calls=[
        __import__("services.llm_service", fromlist=["ToolCallRequest"]).ToolCallRequest(
            id="t", name="search_mutual_funds", arguments='{"query": "HD')])
    result = run(FakeLLM([bad, respond_text("Could not search.")]))
    assert errors(result) == ["invalid_arguments"] and result.http.calls == []
    assert any(e["event"] == "model_response_incomplete" and e["has_tool_calls"] for e in result.trace.events)


# ====================== 14-15. Execution summary and isolation ======================

def test_trace_execution_summary(run, settings):
    http = CountingHTTP()
    responses = iter([fake_http_response(status_code=503)])

    def flaky(url, params=None, timeout=None):
        return next(responses, None) or http(url, params, timeout)

    llm = FakeLLM([respond_tools(search("HDFC", "a"), search("", "b")), respond_tools(search("HDFC", "c")),
                   respond_text("done")])
    result = run(llm, http=flaky)
    ex = result.trace.execution
    assert ex["run_id"] == result.trace.run_id and ex["started_at"] and ex["deadline_at"]
    assert ex["limits"] == {"run_timeout_seconds": settings.agent_run_timeout_seconds,
                            "max_tool_calls_per_turn": settings.max_tool_calls_per_turn,
                            "max_tool_calls_per_run": settings.max_tool_calls_per_run,
                            "max_stock_calls_per_run": settings.max_stock_calls_per_run}
    assert ex["tool_calls"] == {"admitted": 2, "succeeded": 2, "failed": 1, "per_turn": {"1": 1, "2": 1},
                                "stock_calls": 0, "rejected_validation": 1, "rejected_limit": 0,
                                "rejected_deadline": 0, "blocked_repeats": 0}
    assert ex["cache"] == {"hits": 1, "misses": 1}
    assert ex["retries"] == 1 and ex["provider_attempts"] == 2
    assert ex["final_status"] == "completed" and ex["duration_ms"] >= 0
    saved = json.loads((settings.trace_dir / f"{result.trace.run_id}.json").read_text())
    assert saved["summary"]["execution"] == ex and "execution" not in saved  # one copy, in the summary
    run_end = result.trace.events[-1]
    assert run_end["event"] == "run_end" and run_end["cache_hits"] == 1 and run_end["retries"] == 1
    assert "cache hits=1" in result.trace.render_text()


def test_concurrent_runs_have_isolated_state(settings):
    # 3 identical searches per run: loop detection (added later, default 2) is raised so this tests isolation only
    settings = dataclasses.replace(settings, max_identical_tool_calls=5)
    registry = build_research_registry(settings)
    http = CountingHTTP()

    def one_run(query):
        llm = FakeLLM([respond_tools(search(query, "a")), respond_tools(search(query, "b")),
                       respond_tools(search(query, "c")), respond_text("done")])
        return run_graph_agent(query, settings=settings, llm=llm, registry=registry)

    with patch(MF_HTTP, side_effect=http):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(one_run, ["HDFC", "HDFC"]))  # same question at the same time
    assert len(http.calls) == 2  # one real search per run; neither run used the other's cache
    for result in results:
        assert result.trace.execution["cache"] == {"hits": 2, "misses": 1}
        assert result.trace.execution["tool_calls"]["admitted"] == 3
    assert results[0].trace.run_id != results[1].trace.run_id


# ====================== 16. FailedCallGuard still works with the new controls ======================

def test_failed_call_guard_still_blocks_and_does_not_use_limits(run, settings):
    s = dataclasses.replace(settings, max_tool_calls_per_run=10)
    same = {"scheme_code": 99999999}
    llm = FakeLLM([respond_tools(tool_call("get_mutual_fund_nav", same, f"c{i}")) for i in range(3)]
                  + [respond_text("No data for that code.")])
    result = run(llm, settings_override=s)
    assert errors(result) == ["not_found", "repeated_call_blocked", "repeated_call_blocked"]
    calls = result.trace.execution["tool_calls"]
    assert calls["admitted"] == 1 and calls["blocked_repeats"] == 2
    assert FailedCallGuard.MAX_TRANSIENT_FAILURES == 2


def test_raw_agent_is_unaffected(settings):
    """The Week 1 raw loop calls registry.execute without a RunControl: no limits, no cache."""
    from agent.agent_loop import run_agent
    from tools.tool_registry import build_default_registry
    http = CountingHTTP()
    llm = FakeLLM([respond_tools(search("HDFC", "a"), search("HDFC", "b")), respond_text("done")])
    with patch(MF_HTTP, side_effect=http):
        result = run_agent("q", llm, build_default_registry(settings), model_name="m")
    assert result.status == "completed" and len(http.calls) == 2


# ====================== Eval runner --repeat (offline) ======================

@pytest.fixture
def run_evals(monkeypatch, tmp_path):
    from evals import run_evals as module
    monkeypatch.setattr(module, "ROOT", tmp_path)
    return module


def fake_case_result(case, seconds, outcome="PASS", tokens=None):
    return {"id": case["id"], "category": case["category"], "question": case["question"],
            "expected_behavior": case["expected_behavior"], "outcome": outcome, "failure_reasons": [],
            "checks": [], "actual": {"status": "completed", "tool_sequence": [], "model_calls": 1,
                                     "answer_excerpt": ""},
            "seconds": seconds, "token_usage": tokens if tokens is not None else "unavailable",
            "trace_file": "traces/x.json"}


def test_repeat_count_validation(run_evals):
    import argparse
    assert run_evals.repeat_count("3") == 3
    for bad in ("0", "-1", "11", "two"):
        with pytest.raises(argparse.ArgumentTypeError):
            run_evals.repeat_count(bad)


def test_default_run_is_unchanged(run_evals, monkeypatch, capsys):
    monkeypatch.setattr(run_evals, "run_case", lambda case: fake_case_result(case, 2.0))
    monkeypatch.setattr(sys, "argv", ["run_evals.py", "--ids", "GD09"])
    assert run_evals.main() == 0
    out = capsys.readouterr().out
    assert "GD09 ... PASS" in out and "#1" not in out and "Per case" not in out and "Note: --repeat" not in out
    saved = json.loads(next((run_evals.ROOT / "traces" / "evals").glob("results_*.json")).read_text())
    assert "repeat" not in saved["summary"] and "repeat" not in saved["results"][0]


def test_repeat_runs_each_case_n_times_and_reports_stats(run_evals, monkeypatch, capsys):
    durations = iter([1.0, 3.0, 8.0, 2.0, 2.0, 2.0])
    outcomes = iter(["PASS", "FAIL", "PASS", "PASS", "PASS", "PASS"])

    def fake(case):
        tokens = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 100} if case["id"] == "GD10" else None
        return fake_case_result(case, next(durations), next(outcomes), tokens)

    monkeypatch.setattr(run_evals, "run_case", fake)
    monkeypatch.setattr(sys, "argv", ["run_evals.py", "--ids", "GD09,GD10", "--repeat", "3"])
    assert run_evals.main() == 1  # one repetition failed
    out = capsys.readouterr().out
    assert "Note: --repeat 3" in out and "GD09 #2 ... FAIL" in out
    saved = json.loads(next((run_evals.ROOT / "traces" / "evals").glob("results_*.json")).read_text())
    assert [r["repeat"] for r in saved["results"]] == [1, 2, 3, 1, 2, 3]
    summary = saved["summary"]
    assert summary["total"] == 6 and summary["passed"] == 5 and summary["failed"] == 1 and summary["repeat"] == 3
    gd09 = summary["repeat_summary"]["cases"]["GD09"]
    assert gd09["passed"] == 2 and gd09["outcomes"] == ["PASS", "FAIL", "PASS"]
    assert gd09["latency"] == {"mean_s": 4.0, "median_s": 3.0, "min_s": 1.0, "max_s": 8.0}
    assert gd09["tokens"].startswith("unavailable (0 of 3")  # never estimated
    assert summary["repeat_summary"]["cases"]["GD10"]["tokens"] == {"total_tokens": 300, "mean_total_tokens": 100}
    assert summary["repeat_summary"]["tokens"].startswith("unavailable (3 of 6")
