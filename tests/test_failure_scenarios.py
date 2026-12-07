"""Week 2 Day 5: end-to-end failure scenarios for the complete harness.

Each scenario runs the real LangGraph agent (run_graph_agent) with deterministic fakes:
a scripted FakeLLM, mocked HTTP (one URL router per test, because every tool module shares
requests.get), or a real LLMService pointed at a closed local port. No live provider or model
credits are used.

A  context limit exceeded            E  truncated model response
B  slow financial data provider      F  execution limit exceeded
C  provider rate limit (HTTP 429)    G  model endpoint failure
D  financial answer mismatch         H  cache and state isolation
"""

import dataclasses
import io
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
import requests

from agent.graph_agent import run_graph_agent
from config import load_settings
from services.llm_service import LLMResponse, LLMService
from services.structured_logging import setup_logging
from tests.conftest import fake_http_response
from tests.test_agent_loop import FakeLLM, respond_text, respond_tools, tool_call
from tests.test_graph_agent import BODIES, router
from tools.tool_registry import build_research_registry

MF_HTTP = "tools.mutual_fund_tools.requests.get"
SECRET_KEY = "sk-test-DAY5SECRETVALUE"
AV_SECRET = "AVDAY5SECRET123"


@pytest.fixture
def logs():
    stream = io.StringIO()
    handler = setup_logging("json", logging.INFO, stream=stream)
    yield lambda: stream.getvalue()
    logging.getLogger().removeHandler(handler)


def run(settings, llm, http=router, question="q"):
    with patch(MF_HTTP, side_effect=http):
        return run_graph_agent(question, settings=settings, llm=llm, registry=build_research_registry(settings))


def saved(settings, result) -> dict:
    return json.loads((settings.trace_dir / f"{result.trace.run_id}.json").read_text())


def nav(code, call_id, **extra):
    return tool_call("get_mutual_fund_nav", {"scheme_code": code, **extra}, call_id)


def search(query, call_id):
    return tool_call("search_mutual_funds", {"query": query}, call_id)


def stock(symbol, call_id):
    return tool_call("get_stock_history", {"symbol": symbol, "period": "1m"}, call_id)


def tool_results(messages) -> dict:
    return {m["tool_call_id"]: json.loads(m["content"]) for m in messages if m["role"] == "tool"}


def latest_nav(code):
    return BODIES[f"/mf/{code}"]["data"][0]["nav"]


# ====================== A. Context limit exceeded ======================

def test_a_context_limit_tries_compaction_then_stops_without_figures(settings):
    big = [{"schemeCode": 300000 + i, "schemeName": f"HDFC Example Fund {i} - Regular Plan - Growth"} for i in range(40)]

    def http(url, params=None, timeout=None):
        if url.endswith("/mf/search"):
            return fake_http_response(json_data=big)
        return router(url, params, timeout)

    # Measure the requests with an unlimited budget, then choose a budget that the first two
    # requests fit, but the third does not even after compacting the older search result.
    def script():
        return FakeLLM([respond_tools(search("hdfc", "s1")), respond_tools(search("hdfc example", "s2")),
                        respond_text("HDFC Example Fund 3 has a NAV of ₹123.45.")])

    probe = script()
    run(dataclasses.replace(settings, max_context_tokens=10**6), probe, http=http)
    from agent.context_manager import ContextManager, compact_tool_content
    manager = ContextManager(10**6, tool_definitions=build_research_registry(settings).get_definitions())
    third = probe.received[2]
    compacted = [dict(m, content=compact_tool_content(m["content"])) if m.get("tool_call_id") == "s1" else m
                 for m in third]
    budget = manager.estimate(compacted) - 1  # 1 token short after the only safe compaction
    assert manager.estimate(probe.received[1]) <= budget

    s = dataclasses.replace(settings, max_context_tokens=budget)
    llm = script()
    result = run(s, llm, http=http)

    assert result.status == "context_limit_exceeded"
    assert len(llm.received) == 2  # the third model call (which would have answered) was never made
    assert "₹" not in result.final_answer and "No financial figures" in result.final_answer
    trace = saved(s, result)
    event = next(e for e in trace["events"] if e["event"] == "context_limit_exceeded")
    assert event["compaction_attempted"] is True and event["compacted_tool_call_ids"] == ["s1"]
    assert trace["summary"]["context"]["compacted_tool_results"] == 1
    assert trace["failure"]["category"] == "context" and trace["summary"]["grounding"]["status"] == "skipped"
    assert len(trace["tool_calls"][0]["result"]["data"]["results"]) == 20  # evidence kept uncompacted in the trace


# ====================== B. Slow financial data provider ======================

def slow_router(slow_code, delay=0.0):
    calls = []
    lock = threading.Lock()

    def http(url, params=None, timeout=None):
        with lock:
            calls.append((url, timeout))
        if url.endswith(f"/mf/{slow_code}"):
            time.sleep(min(delay, timeout or delay))
            raise requests.Timeout("read timed out")
        return router(url, params, timeout)

    http.calls = calls
    return http


def test_b_slow_provider_is_retried_once_and_other_results_are_kept(settings):
    http = slow_router(103504)
    answers = {}

    def answer(messages):
        answers.update(tool_results(messages))
        return respond_text("HDFC Large Cap Fund data retrieved; SBI Large Cap Fund timed out.")(messages)

    result = run(settings, FakeLLM([respond_tools(nav(102000, "ok"), nav(103504, "slow")), answer]), http=http)

    assert result.status == "completed"
    assert answers["ok"]["ok"] is True and answers["ok"]["data"]["latest_nav"] == latest_nav(102000)
    error = answers["slow"]["error"]
    assert (error["type"], error["category"], error["retryable"]) == ("timeout", "timeout", True)
    assert "http" not in error["message"].lower()  # no URL in the message the model sees
    slow_attempts = result.trace.tool_calls[1].attempts
    assert [a["outcome"] for a in slow_attempts] == ["timeout", "timeout"]  # MFAPI_MAX_RETRIES=1
    assert [a["decision"] for a in slow_attempts] == ["retry", "give_up_retries_exhausted"]
    assert result.trace.execution["retries"] == 1 and result.trace.execution["tool_calls"]["failed"] == 1


def test_b_slow_provider_cannot_overrun_the_run_deadline(settings):
    s = dataclasses.replace(settings, agent_run_timeout_seconds=2.0, mfapi_timeout_seconds=1.0)
    http = slow_router(102000, delay=0.8)
    llm = FakeLLM([respond_tools(nav(102000, "slow")), respond_text("never reached")])
    started = time.monotonic()
    result = run(s, llm, http=http)
    elapsed = time.monotonic() - started

    assert result.status == "timeout" and elapsed < 2.5
    assert all(timeout <= 2.0 for _, timeout in http.calls)  # every attempt bounded by the time left
    assert len(llm.steps) == 1  # no model call started after the deadline
    assert result.trace.failure == {"category": "timeout", "type": "run_deadline_exceeded",
                                    "message": "run exceeded 2s"}
    assert saved(s, result)["summary"]["execution"]["deadline_exceeded"] is True


# ====================== C. Provider rate limit (HTTP 429) ======================

def rate_limited(retry_after: str | None, then_ok: bool = True):
    calls = []

    def http(url, params=None, timeout=None):
        if url.endswith("/mf/102000"):
            calls.append(time.monotonic())
            if len(calls) == 1 or not then_ok:
                response = fake_http_response(status_code=429)
                response.headers = {"Retry-After": retry_after} if retry_after else {}
                return response
        return router(url, params, timeout)

    http.calls = calls
    return http


def test_c_retry_after_is_honoured_and_visible_in_the_trace(settings):
    # base backoff 5 s: a 1 s wait proves the Retry-After header, not the backoff, set the delay
    s = dataclasses.replace(settings, mfapi_retry_backoff_seconds=5, retry_jitter=False)
    http = rate_limited("1")
    result = run(s, FakeLLM([respond_tools(nav(102000, "n")), respond_text("NAV retrieved.")]), http=http)

    assert len(http.calls) == 2 and 0.9 <= http.calls[1] - http.calls[0] < 2.0
    first = result.trace.tool_calls[0].attempts[0]
    assert (first["outcome"], first["retry_after_s"], first["sleep_s"], first["decision"]) == ("http_429", 1.0, 1.0, "retry")
    assert result.trace.tool_calls[0].status == "ok"
    failed = [e for e in saved(s, result)["events"] if e["event"] == "provider_attempt_failed"]
    assert len(failed) == 1 and failed[0]["outcome"] == "http_429"


def test_c_retry_after_longer_than_the_cap_is_not_waited_for(settings):
    s = dataclasses.replace(settings, retry_after_max_seconds=10)
    http = rate_limited("120", then_ok=False)
    results = {}

    def answer(messages):
        results.update(tool_results(messages))
        return respond_text("The data provider is rate limiting requests; please try again later.")(messages)

    started = time.monotonic()
    result = run(s, FakeLLM([respond_tools(nav(102000, "n")), answer]), http=http)
    assert time.monotonic() - started < 1 and len(http.calls) == 1
    error = results["n"]["error"]
    assert (error["type"], error["category"], error["retryable"]) == ("rate_limited", "rate_limit", True)
    assert "mfapi.test" not in json.dumps(results) and "Retry-After" not in error["message"]
    assert result.trace.tool_calls[0].attempts[0]["decision"] == "give_up_retry_after_too_long"


def test_c_retry_budget_stops_retries(settings):
    # one more attempt (1 s timeout + 1 s backoff) would exceed a 1.5 s budget for the request
    s = dataclasses.replace(settings, retry_budget_seconds=1.5, mfapi_retry_backoff_seconds=1, retry_jitter=False)
    http = rate_limited(None, then_ok=False)
    result = run(s, FakeLLM([respond_tools(nav(102000, "n")), respond_text("rate limited")]), http=http)
    assert len(http.calls) == 1
    assert result.trace.tool_calls[0].attempts[0]["decision"] == "give_up_budget"
    assert result.trace.tool_calls[0].result["error"]["type"] == "rate_limited"


# ====================== D. Financial answer mismatch ======================

def wrong_nav_answer(messages):
    real = tool_results(messages)["n"]["data"]["latest_nav"]
    wrong = f"{float(real) + 7.13:.2f}"
    return respond_text(f"The latest NAV of HDFC Large Cap Fund is ₹{wrong} (MFapi.in).")(messages)


def test_d_confirmed_nav_mismatch_withholds_the_answer_by_default(settings, logs):
    assert settings.grounding_policy == "block_confirmed"
    result = run(settings, FakeLLM([respond_tools(nav(102000, "n")), wrong_nav_answer]))

    assert result.status == "grounding_failed"
    assert "withheld" in result.final_answer and "does not match" in result.final_answer
    trace = saved(settings, result)
    grounding = trace["summary"]["grounding"]
    assert grounding["confirmed_mismatch"] == 1 and grounding["blocked"] is True
    assert grounding["policy"] == "block_confirmed"
    assert "is ₹" in grounding["withheld_answer"]  # the model's answer is kept, not silently edited
    assert trace["tool_calls"][0]["result"]["data"]["latest_nav"] == latest_nav(102000)  # evidence kept
    assert trace["failure"] == {"category": "grounding", "type": "confirmed_figure_mismatch",
                                "message": "1 NAV/price figure(s) not found in this run's tool data"}
    assert trace["summary"]["execution"]["final_status"] == "grounding_failed"
    warnings = [json.loads(line) for line in logs().splitlines() if '"WARNING"' in line or '"ERROR"' in line]
    assert [w["event"] for w in warnings] == ["grounding_check"]  # one warning for the failure


def test_d_warn_policy_records_the_mismatch_but_keeps_the_answer(settings):
    s = dataclasses.replace(settings, grounding_policy="warn")
    result = run(s, FakeLLM([respond_tools(nav(102000, "n")), wrong_nav_answer]))
    assert result.status == "completed" and "₹" in result.final_answer
    grounding = saved(s, result)["summary"]["grounding"]
    assert grounding["confirmed_mismatch"] == 1 and "blocked" not in grounding and grounding["policy"] == "warn"


@pytest.mark.parametrize("answer_text", [
    "HDFC Large Cap Fund returned 99.99% over the period.",            # percentage: warn only
    "The NAV was about ₹2500.",                                        # round amount
    "HDFC Large Cap Fund is solid. Its NAV is ₹2,345.67.",             # fund not in the same sentence
    "HDFC Large Cap Fund and SBI Large Cap Fund: NAV ₹2,345.67.",      # two funds: association unclear
    "For example, if HDFC Large Cap Fund's NAV were ₹2,345.67, ...",   # explanatory example
])
def test_d_unconfirmed_findings_never_block(settings, answer_text):
    llm = FakeLLM([respond_tools(nav(102000, "n", period="1y"), nav(103504, "m", period="1y")),
                   respond_text(answer_text)])
    result = run(settings, llm)
    assert result.status == "completed" and result.final_answer == answer_text
    assert result.trace.grounding["confirmed_mismatch"] == 0


def test_d_correct_and_rounded_figures_pass_under_the_blocking_policy(settings):
    def answer(messages):
        real = tool_results(messages)["n"]["data"]["latest_nav"]
        return respond_text(f"HDFC Large Cap Fund's latest NAV is ₹{float(real):,.2f} (exact: {real}).")(messages)

    result = run(settings, FakeLLM([respond_tools(nav(102000, "n")), answer]))
    assert result.status == "completed"
    assert result.trace.grounding["verified"] >= 2 and result.trace.grounding["potential_mismatch"] == 0


def test_grounding_policy_setting_is_validated(monkeypatch, tmp_path):
    monkeypatch.setenv("GROUNDING_POLICY", "block_everything")
    with pytest.raises(ValueError, match="GROUNDING_POLICY"):
        load_settings(env_file=tmp_path / "missing.env")
    monkeypatch.setenv("GROUNDING_POLICY", "warn")
    assert load_settings(env_file=tmp_path / "missing.env").grounding_policy == "warn"


# ====================== E. Truncated model response ======================

def test_e_truncated_final_answer_is_not_presented(settings):
    cut = lambda messages: LLMResponse(content="HDFC Large Cap Fund's latest NAV is ₹11", finish_reason="length",
                                       latency_ms=5)
    result = run(settings, FakeLLM([respond_tools(nav(102000, "n")), cut]))
    assert result.status == "incomplete_response"
    assert "₹11" not in result.final_answer and "cut off" in result.final_answer
    trace = saved(settings, result)
    assert trace["failure"]["type"] == "truncated_response"
    assert any(e["event"] == "model_response_incomplete" for e in trace["events"])
    assert trace["summary"]["grounding"]["status"] == "skipped"


# ====================== F. Execution limit exceeded ======================

def test_f_runaway_tool_calls_are_capped_and_the_run_ends(settings):
    s = dataclasses.replace(settings, max_tool_calls_per_turn=6, max_tool_calls_per_run=15)
    turns = [respond_tools(*[search(f"fund {turn}-{i}", f"c{turn}-{i}") for i in range(10)]) for turn in range(20)]
    llm = FakeLLM(turns)  # the model never stops asking for tools
    http_calls = []

    def http(url, params=None, timeout=None):
        http_calls.append(url)
        return router(url, params, timeout)

    started = time.monotonic()
    result = run(s, llm, http=http)
    assert time.monotonic() - started < 5
    assert result.status == "max_iterations_reached"
    assert len(http_calls) == 15  # per-run cap; per-turn cap of 6 applied on every turn
    calls = result.trace.execution["tool_calls"]
    assert calls["admitted"] == 15 and all(n <= 6 for n in calls["per_turn"].values())
    assert calls["rejected_limit"] == len(result.trace.tool_calls) - 15
    assert result.trace.model_call_count == s.graph_agent_max_model_calls


def test_f_stock_calls_are_capped_separately(settings):
    s = dataclasses.replace(settings, max_stock_calls_per_run=2, alpha_vantage_api_key=AV_SECRET)
    series = {f"2026-11-{d:02d}": {"4. close": f"{1000 + d}.0"} for d in range(1, 29)}
    hits = []

    def http(url, params=None, timeout=None):
        if "/query" in url:
            hits.append(params.get("symbol"))
            return fake_http_response(json_data={"Meta Data": {}, "Time Series (Daily)": series})
        return router(url, params, timeout)

    llm = FakeLLM([respond_tools(*[stock(f"S{i}.BSE", f"st{i}") for i in range(4)]), respond_text("done")])
    result = run(s, llm, http=http)
    assert hits == ["S0.BSE", "S1.BSE"]
    assert [t.result.get("error", {}).get("type") for t in result.trace.tool_calls[2:]] == ["stock_limit_exceeded"] * 2
    assert AV_SECRET not in json.dumps(saved(s, result))


# ====================== G. Model endpoint failure ======================

def test_g_unreachable_model_endpoint_gives_model_error_and_leaks_nothing(settings, logs):
    s = dataclasses.replace(settings, openai_base_url="http://127.0.0.1:9/v1", openai_api_key=SECRET_KEY,
                            alpha_vantage_api_key=AV_SECRET, llm_timeout_seconds=2, llm_connect_timeout_seconds=1)
    with patch(MF_HTTP, side_effect=router):
        result = run_graph_agent("What is the NAV of HDFC Large Cap Fund?", settings=s, llm=LLMService(s),
                                 registry=build_research_registry(s))

    assert result.status == "model_error"
    assert "No financial data was retrieved or estimated" in result.final_answer
    trace = saved(s, result)
    assert trace["failure"]["category"] == "model" and trace["failure"]["type"] == "model_unavailable"
    everything = result.final_answer + json.dumps(trace) + logs()
    for secret in (SECRET_KEY, AV_SECRET):
        assert secret not in everything
    assert "127.0.0.1:9" not in result.final_answer  # no endpoint details for the user


# ====================== H. Cache and state isolation ======================

def counting_router():
    calls = []
    lock = threading.Lock()

    def http(url, params=None, timeout=None):
        with lock:
            calls.append(url)
        return router(url, params, timeout)

    http.calls = calls
    return http


def test_h_identical_calls_in_one_run_reuse_the_result_but_not_across_runs(settings):
    def script():
        return FakeLLM([respond_tools(nav(102000, "a")), respond_tools(nav(102000, "b")), respond_text("done")])

    http = counting_router()
    first = run(settings, script(), http=http)
    assert len(http.calls) == 1 and first.trace.execution["cache"] == {"hits": 1, "misses": 1}
    assert first.trace.tool_calls[1].result["cached"] is True

    second = run(settings, script(), http=http)
    assert len(http.calls) == 2  # a new run fetched again: nothing was reused from the first run
    assert second.trace.tool_calls[0].cache == "miss"


def test_h_concurrent_runs_do_not_share_counters_cache_or_context(settings):
    tight = dataclasses.replace(settings, max_tool_calls_per_run=1)
    http = counting_router()
    barrier = threading.Barrier(3)

    def slow_turn(step):
        def _step(messages):
            barrier.wait(timeout=5)  # all three runs are inside the graph at the same time
            return step(messages)
        return _step

    def go(args):
        s, calls = args
        return run(s, FakeLLM([slow_turn(respond_tools(*calls)), respond_text("done")]), http=http)

    jobs = [(settings, [nav(102000, "x"), nav(102000, "y")]),
            (tight, [nav(103504, "p"), nav(102000, "q")]),
            (settings, [search("hdfc", "s")])]
    with ThreadPoolExecutor(max_workers=3) as pool:
        a, b, c = list(pool.map(go, jobs))

    assert a.trace.execution["tool_calls"]["admitted"] == 2 and a.trace.execution["cache"]["hits"] == 1
    assert b.trace.execution["tool_calls"]["admitted"] == 1 and b.trace.execution["tool_calls"]["rejected_limit"] == 1
    assert b.trace.execution["cache"]["hits"] == 0  # did not see run a's cached 102000 result
    assert c.trace.execution["tool_calls"]["admitted"] == 1 and c.trace.execution["cache"]["hits"] == 0
    assert len({a.trace.run_id, b.trace.run_id, c.trace.run_id}) == 3
    assert [r.trace.context["peak_estimated_tokens"] > 0 for r in (a, b, c)] == [True] * 3
    assert all(r.trace.context["compacted_tool_results"] == 0 for r in (a, b, c))
