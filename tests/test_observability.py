"""Week 2 Day 4: context budget, structured JSON logging, token usage and cost, answer grounding,
trace summary and eval metrics.

Offline: the model is a scripted FakeLLM (or a mocked OpenAI client) and HTTP is mocked.
No live provider or model credits are used.
"""

import dataclasses
import io
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import requests

from agent.context_manager import ContextLimitExceeded, ContextManager, compact_tool_content
from agent.grounding import check_answer
from agent.graph_agent import run_graph_agent
from agent.tracing import ModelCallRecord, RunTrace
from config import load_settings
from services.llm_service import LLMService
from services.structured_logging import (JsonFormatter, TextFormatter, log_context, log_event, redact,
                                         register_secret, setup_logging)
from services.usage import Pricing, aggregate_usage, pricing_from_settings
from tests.conftest import fake_http_response
from tests.test_agent_loop import FakeLLM, respond_text, respond_tools, tool_call
from tests.test_graph_agent import router
from tools.tool_registry import build_research_registry

MF_HTTP = "tools.mutual_fund_tools.requests.get"
USAGE = {"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200}


@pytest.fixture
def logs():
    """Capture structured log lines (JSON) emitted during a test."""
    stream = io.StringIO()
    handler = setup_logging("json", logging.INFO, stream=stream)
    yield lambda: [json.loads(line) for line in stream.getvalue().splitlines()]
    logging.getLogger().removeHandler(handler)


def run(settings, llm, http=router, question="q"):
    with patch(MF_HTTP, side_effect=http):
        return run_graph_agent(question, settings=settings, llm=llm, registry=build_research_registry(settings))


def nav(code, call_id):
    return tool_call("get_mutual_fund_nav", {"scheme_code": code}, call_id)


def search(query, call_id):
    return tool_call("search_mutual_funds", {"query": query}, call_id)


def tool_msg(call_id, result):
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(result)}


def assistant_calls(*ids):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": i, "type": "function", "function": {"name": "search_mutual_funds",
                                                                         "arguments": "{}"}} for i in ids]}


BIG_SEARCH = {"ok": True, "data": {"query": "hdfc", "count": 40, "results": [
    {"scheme_code": 100000 + i, "scheme_name": f"HDFC Example Fund {i} - Regular Plan - Growth Option"}
    for i in range(40)], "source": "MFapi.in"}}
NAV_RESULT = {"ok": True, "data": {"scheme_code": 102000, "scheme_name": "HDFC Large Cap Fund - Regular Plan - Growth",
                                   "latest_nav": "1192.76200", "latest_nav_date": "2026-12-15",
                                   "history": [{"date": f"2026-11-{d:02d}", "nav": f"{1100 + d}.12345"}
                                               for d in range(1, 29)],
                                   "period": {"return_pct": 3.48, "cagr_pct": 3.48}, "source": "MFapi.in"}}


def conversation():
    """system, user, turn 1 (big search), turn 2 (NAV) = the latest, active tool turn."""
    return [{"role": "system", "content": "SYSTEM PROMPT"}, {"role": "user", "content": "Latest NAV of HDFC Large Cap?"},
            assistant_calls("c1"), tool_msg("c1", BIG_SEARCH),
            assistant_calls("c2"), tool_msg("c2", NAV_RESULT)]


def assert_pairs(messages):
    """Every assistant tool call is answered by exactly one tool message, and vice versa."""
    calls = [tc["id"] for m in messages if m["role"] == "assistant" for tc in m.get("tool_calls") or []]
    results = [m["tool_call_id"] for m in messages if m["role"] == "tool"]
    assert sorted(calls) == sorted(results) and len(set(results)) == len(results)


# ====================== 1. Context budget ======================

def test_context_within_budget_is_sent_unchanged():
    manager = ContextManager(max_tokens=100_000)
    messages = conversation()
    sent, info = manager.prepare(messages)
    assert sent == messages and info is None
    assert manager.summary()["trim_events"] == 0 and manager.summary()["peak_estimated_tokens"] > 0


def test_context_over_budget_compacts_old_tool_results_only():
    messages = conversation()
    full = ContextManager(max_tokens=100_000).estimate(messages)
    manager = ContextManager(max_tokens=full - 300)
    sent, info = manager.prepare(messages)
    assert manager.estimate(sent) <= manager.max_tokens < full
    assert info["compacted_tool_call_ids"] == ["c1"] and info["estimated_tokens_before"] == full
    old = json.loads(sent[3]["content"])
    assert old["compacted"] is True and len(old["data"]["results"]) == 5 and old["data"]["results_omitted"] == 35
    assert sent[5] == messages[5]  # the latest tool turn is untouched


def test_system_prompt_and_user_request_are_preserved():
    messages = conversation()
    manager = ContextManager(max_tokens=ContextManager(10**6).estimate(messages) - 300)
    sent, _ = manager.prepare(messages)
    assert sent[0] == messages[0] and sent[1] == messages[1]
    assert [m["role"] for m in sent] == [m["role"] for m in messages]


def test_tool_call_and_result_pairing_survives_trimming():
    messages = conversation()
    manager = ContextManager(max_tokens=ContextManager(10**6).estimate(messages) - 300)
    sent, _ = manager.prepare(messages)
    assert len(sent) == len(messages)  # nothing removed
    assert_pairs(sent)
    assert [m.get("tool_call_id") for m in sent] == [m.get("tool_call_id") for m in messages]


def test_compaction_keeps_every_financial_value_exactly():
    compacted = json.loads(compact_tool_content(json.dumps(NAV_RESULT)))
    data = compacted["data"]
    assert data["latest_nav"] == "1192.76200" and data["latest_nav_date"] == "2026-12-15"
    assert data["period"] == {"return_pct": 3.48, "cagr_pct": 3.48}
    assert data["history"] == NAV_RESULT["data"]["history"][:5] and data["history_omitted"] == 23
    assert "omitted" in compacted["compaction_note"]


def test_latest_tool_turn_is_never_compacted_even_when_over_budget():
    messages = conversation()
    probe = ContextManager(10**6)
    compacted_old = dict(messages[3], content=compact_tool_content(messages[3]["content"]))
    fits_after_compaction = probe.estimate(messages[:3] + [compacted_old] + messages[4:])
    # 1 token short even after compacting the old search: the latest NAV result (which would also
    # shrink if compacted) must not be touched, so the manager refuses instead.
    manager = ContextManager(max_tokens=fits_after_compaction - 1)
    snapshot = json.loads(json.dumps(messages))
    with pytest.raises(ContextLimitExceeded):
        manager.prepare(messages)
    assert messages == snapshot  # the caller's messages are never modified
    sent, _ = ContextManager(max_tokens=fits_after_compaction).prepare(messages)
    assert json.loads(sent[5]["content"]) == NAV_RESULT and json.loads(sent[3]["content"])["compacted"] is True


def test_context_limit_error_when_safe_trimming_is_impossible():
    manager = ContextManager(max_tokens=50)
    with pytest.raises(ContextLimitExceeded) as exc:
        manager.prepare(conversation())
    assert exc.value.budget_tokens == 50 and exc.value.estimated_tokens > 50
    assert manager.summary()["limit_exceeded"] is True


def test_graph_stops_with_context_limit_status_and_saves_trace(settings):
    s = dataclasses.replace(settings, max_context_tokens=100)  # smaller than system prompt + tool definitions
    llm = FakeLLM([respond_text("should never be called")])
    result = run(s, llm)
    assert result.status == "context_limit_exceeded" and llm.received == []
    assert "No financial figures" in result.final_answer
    assert result.trace.failure["category"] == "context"
    saved = json.loads((s.trace_dir / f"{result.trace.run_id}.json").read_text())
    assert saved["summary"]["context"]["limit_exceeded"] is True
    assert any(e["event"] == "context_limit_exceeded" for e in saved["events"])


def test_graph_compacts_older_results_and_still_answers(settings):
    big = [{"schemeCode": 200000 + i, "schemeName": f"HDFC Example Fund {i} - Regular Plan - Growth"} for i in range(40)]
    # Budget: what the first two requests need, so the third (with two big search results) only fits
    # once the older one is compacted. Sizes are measured from a run with an unlimited budget.
    unlimited = dataclasses.replace(settings, max_context_tokens=10**6)
    http_calls = []

    def http(url, params=None, timeout=None):
        http_calls.append(url)
        if url.endswith("/mf/search"):
            return fake_http_response(json_data=big)
        return router(url, params, timeout)

    def script():
        return FakeLLM([respond_tools(search("hdfc", "s1")), respond_tools(search("hdfc example", "s2")),
                        respond_text("done")])

    probe_llm = script()
    run(unlimited, probe_llm, http=http)
    manager = ContextManager(10**6, tool_definitions=build_research_registry(settings).get_definitions())
    sizes = [manager.estimate(request) for request in probe_llm.received]
    one_result = manager.message_tokens([m for m in probe_llm.received[-1] if m["role"] == "tool"][0])
    budget = sizes[2] - one_result // 2  # over budget uncompacted; compaction saves far more than half
    assert sizes[1] <= budget < sizes[2]
    s = dataclasses.replace(settings, max_context_tokens=budget)

    llm = script()
    result = run(s, llm, http=http)
    assert result.status == "completed"
    last_request = llm.received[-1]
    first, latest = [json.loads(m["content"]) for m in last_request if m["role"] == "tool"]
    assert first.get("compacted") is True and latest.get("compacted") is None
    assert_pairs(last_request)
    assert result.trace.context["trim_events"] >= 1
    assert any(e["event"] == "context_trimmed" for e in result.trace.events)
    # the trace keeps the full, uncompacted tool result
    assert len(result.trace.tool_calls[0].result["data"]["results"]) > 5


def test_context_state_is_isolated_between_runs(settings):
    tight = dataclasses.replace(settings, max_context_tokens=100)
    roomy = settings

    def one(s):
        return run(s, FakeLLM([respond_tools(nav(102000, "n1")), respond_text("NAV done")]))

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(one, [tight, roomy])
    assert a.status == "context_limit_exceeded" and b.status == "completed"
    assert b.trace.context["limit_exceeded"] is False and b.trace.context["compacted_tool_results"] == 0


def test_context_estimate_is_labelled_as_an_approximation(settings):
    result = run(settings, FakeLLM([respond_text("hello")]))
    summary = result.trace.to_dict()["summary"]["context"]
    assert "approximation" in summary["estimate_method"] and "not an exact token count" in summary["estimate_method"]


# ====================== 2. Structured JSON logging ======================

def test_json_log_lines_are_valid_json_with_required_fields(settings, logs):
    run(settings, FakeLLM([respond_tools(nav(102000, "n1")), respond_text("done")]))
    lines = logs()
    assert lines, "no log lines captured"
    for line in lines:
        assert {"timestamp", "level", "event", "run_id"} <= line.keys()
    events = {line["event"] for line in lines}
    assert {"run_start", "model_call_start", "model_call_end", "tool_start", "tool_validation", "tool_cache",
            "tool_end", "run_end"} <= events
    tool_end = next(line for line in lines if line["event"] == "tool_end")
    assert tool_end["component"] == "tools" and tool_end["tool_name"] == "get_mutual_fund_nav"
    assert tool_end["status"] == "ok" and "duration_ms" in tool_end and tool_end["operation"] == "execute"
    assert len({line["run_id"] for line in lines}) == 1


def test_retry_lines_carry_run_id_and_attempt(settings, logs):
    calls = {"n": 0}

    def flaky(url, params=None, timeout=None):
        if url.endswith("/mf/102000"):
            calls["n"] += 1
            if calls["n"] == 1:
                raise requests.ConnectionError("down")
        return router(url, params, timeout)

    result = run(settings, FakeLLM([respond_tools(nav(102000, "n1")), respond_text("done")]), http=flaky)
    retry_lines = [line for line in logs() if line["event"] == "provider_attempt"]
    assert retry_lines and retry_lines[0]["retry_attempt"] == 1 and retry_lines[0]["decision"] == "retry"
    assert retry_lines[0]["run_id"] == result.trace.run_id and retry_lines[0]["component"] == "provider"


def test_one_warning_per_failed_tool_call(settings, logs):
    def down(url, params=None, timeout=None):
        raise requests.ConnectionError("down")

    result = run(settings, FakeLLM([respond_tools(nav(102000, "n1")), respond_text("could not get it")]), http=down)
    warnings = [line for line in logs() if line["level"] in ("WARNING", "ERROR")]
    assert [w["event"] for w in warnings] == ["tool_end"]  # retries, validation, run_end: INFO only
    assert warnings[0]["error_type"] == "connection_error" and warnings[0]["tool_call_id"] == "n1"
    assert len(result.trace.errors) == 1  # the trace still records the failure once


def test_failed_run_is_warned_once(settings, logs):
    s = dataclasses.replace(settings, max_context_tokens=100)
    run(s, FakeLLM([]))
    warnings = [line for line in logs() if line["level"] in ("WARNING", "ERROR")]
    assert [(w["event"], w["status"]) for w in warnings] == [("run_end", "context_limit_exceeded")]
    assert warnings[0]["error_category"] == "context"


def test_secrets_are_redacted_from_log_lines():
    register_secret("sk-live-ABCDEF123456")
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    log = logging.getLogger("test.redaction")
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    try:
        log_event(log, "provider_call", message="GET https://x/query?function=X&apikey=SECRET999&symbol=Y",
                  api_key="plain-secret", headers={"Authorization": "Bearer abc.def.ghi", "Accept": "json"},
                  note="key is sk-live-ABCDEF123456", detail="token=tok123 and Bearer xyz789")
    finally:
        log.removeHandler(handler)
    text = stream.getvalue()
    for secret in ("SECRET999", "plain-secret", "abc.def.ghi", "sk-live-ABCDEF123456", "tok123", "xyz789"):
        assert secret not in text
    line = json.loads(text)
    assert line["api_key"] == "***" and line["headers"]["Authorization"] == "***" and line["headers"]["Accept"] == "json"


def test_settings_secrets_never_reach_logs(settings, logs):
    s = dataclasses.replace(settings, openai_api_key="sk-test-SUPERSECRET42", alpha_vantage_api_key="AVKEY9876543")
    with patch(MF_HTTP, side_effect=router):
        run_graph_agent("what is my key sk-test-SUPERSECRET42 and AVKEY9876543", settings=s,
                        llm=FakeLLM([respond_text("I cannot share keys: AVKEY9876543")]),
                        registry=build_research_registry(s))
    raw = json.dumps(logs())
    assert "SUPERSECRET42" not in raw and "AVKEY9876543" not in raw


def test_large_values_are_truncated_not_dumped():
    out = redact({"text": "x" * 5000, "items": list(range(100))})
    assert len(out["text"]) < 400 and out["text"].endswith("(5000 chars)")
    assert len(out["items"]) == 21 and out["items"][-1] == "...(100 items)"


def test_text_format_is_human_readable():
    record = logging.LogRecord("fundlens.trace", logging.WARNING, __file__, 1, "tool_end", None, None)
    record.structured = {"event": "tool_end", "tool_name": "get_mutual_fund_nav", "status": "error"}
    with log_context("run123"):
        line = TextFormatter().format(record)
    assert line.split()[1:3] == ["WARNING", "tool_end"]
    assert "run_id=run123" in line and "tool_name=get_mutual_fund_nav" in line


def test_setup_logging_is_idempotent():
    root = logging.getLogger()
    first = setup_logging("json", logging.WARNING, stream=io.StringIO())
    second = setup_logging("text", logging.WARNING, stream=io.StringIO())
    try:
        assert first not in root.handlers and second in root.handlers
        assert sum(h.get_name() == "fundlens-structured" for h in root.handlers) == 1
    finally:
        root.removeHandler(second)


def test_raw_loop_trace_keeps_week1_log_lines(caplog):
    trace = RunTrace(question="q", model="m")  # the raw loop's trace: legacy logging on
    with caplog.at_level(logging.WARNING, logger="fundlens.trace"):
        trace.record_error("tool failed")
    assert [r.getMessage() for r in caplog.records] == [f"run={trace.run_id} error=tool failed"]


def test_log_format_setting_is_validated(monkeypatch, tmp_path):
    monkeypatch.setenv("LOG_FORMAT", "xml")
    with pytest.raises(ValueError, match="LOG_FORMAT"):
        load_settings(env_file=tmp_path / "missing.env")


# ====================== 3. Token usage and cost ======================

def test_usage_is_aggregated_across_model_calls():
    summary = aggregate_usage([USAGE, {"prompt_tokens": 1500, "completion_tokens": 300, "total_tokens": 1800}], "claude")
    assert summary["usage_status"] == "complete" and summary["model_calls"] == 2
    assert (summary["input_tokens"], summary["output_tokens"], summary["total_tokens"]) == (2500, 500, 3000)


def test_unavailable_usage_is_not_reported_as_zero():
    summary = aggregate_usage([None, "unavailable"], "claude")
    assert summary["usage_status"] == "unavailable" and summary["calls_with_usage"] == 0
    assert summary["input_tokens"] is None and summary["output_tokens"] is None and summary["total_tokens"] is None
    assert summary["cost"]["status"] == "unavailable" and summary["cost"]["estimated_cost"] is None


def test_partial_usage_gives_partial_totals_and_no_cost():
    pricing = Pricing("claude", 3.0, 15.0, "USD", "test")
    summary = aggregate_usage([USAGE, None], "claude", pricing=pricing)
    assert summary["usage_status"] == "partial" and summary["calls_with_usage"] == 1 and summary["input_tokens"] == 1000
    assert summary["cost"] == {"status": "unavailable", "reason": "usage_partial", "estimated_cost": None}


def test_missing_usage_fields_are_not_invented():
    summary = aggregate_usage([{"prompt_tokens": 10}, {"prompt_tokens": 5}], "claude",
                              pricing=Pricing("claude", 3.0, 15.0))
    assert summary["input_tokens"] == 15 and summary["output_tokens"] is None and summary["total_tokens"] is None
    assert summary["cost"]["reason"] == "input_or_output_tokens_not_reported"


def test_cost_is_calculated_correctly_when_pricing_is_configured():
    pricing = Pricing("claude", input_per_mtok=3.0, output_per_mtok=15.0, currency="USD", source="test sheet 2026-12")
    summary = aggregate_usage([{"prompt_tokens": 1_000_000, "completion_tokens": 400_000, "total_tokens": 1_400_000},
                               {"prompt_tokens": 250_000, "completion_tokens": 100_000, "total_tokens": 350_000}],
                              "claude", pricing=pricing)
    cost = summary["cost"]
    assert cost["status"] == "estimate" and cost["estimated_cost"] == pytest.approx(1.25 * 3 + 0.5 * 15)
    assert cost["currency"] == "USD" and cost["pricing_source"] == "test sheet 2026-12" and "not a bill" in cost["note"]


def test_zero_reported_usage_costs_zero():
    summary = aggregate_usage([{"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}], "claude",
                              pricing=Pricing("claude", 3.0, 15.0))
    assert summary["usage_status"] == "complete" and summary["cost"]["estimated_cost"] == 0.0


def test_pricing_unavailable_or_for_another_model_gives_no_cost():
    assert aggregate_usage([USAGE], "claude")["cost"]["reason"] == "pricing_not_configured"
    mismatch = aggregate_usage([USAGE], "claude", pricing=Pricing("claude-sonnet-x", 3.0, 15.0))["cost"]
    assert mismatch["reason"] == "pricing_model_mismatch" and mismatch["estimated_cost"] is None


def test_pricing_requires_all_settings(settings):
    assert pricing_from_settings(settings) is None
    partial = dataclasses.replace(settings, model_pricing_model="test-model", model_price_input_per_mtok=3.0)
    assert pricing_from_settings(partial) is None
    full = dataclasses.replace(partial, model_price_output_per_mtok=15.0, model_pricing_source="sheet")
    assert pricing_from_settings(full) == Pricing("test-model", 3.0, 15.0, "USD", "sheet")


def test_pricing_settings_load_from_environment(monkeypatch, tmp_path):
    for key, value in {"MODEL_PRICING_MODEL": "claude", "MODEL_PRICE_INPUT_PER_MTOK": "3",
                       "MODEL_PRICE_OUTPUT_PER_MTOK": "15", "MODEL_PRICING_SOURCE": "manual"}.items():
        monkeypatch.setenv(key, value)
    s = load_settings(env_file=tmp_path / "missing.env")
    assert (s.model_price_input_per_mtok, s.model_price_output_per_mtok, s.model_price_currency) == (3.0, 15.0, "USD")
    monkeypatch.setenv("MODEL_PRICE_INPUT_PER_MTOK", "-1")
    with pytest.raises(ValueError, match="MODEL_PRICE_INPUT_PER_MTOK"):
        load_settings(env_file=tmp_path / "missing.env")


def test_graph_run_reports_usage_and_no_cost_by_default(settings):
    llm = FakeLLM([respond_tools(nav(102000, "n1"), usage=USAGE), respond_text("done", usage=USAGE)])
    summary = run(settings, llm).trace.to_dict()["summary"]
    usage = summary["usage"]
    assert usage["model"] == "test-model" and usage["model_calls"] == 2
    assert (usage["input_tokens"], usage["output_tokens"], usage["total_tokens"]) == (2000, 400, 2400)
    assert usage["cost"]["status"] == "unavailable" and usage["cost"]["estimated_cost"] is None
    assert summary["token_usage"] == {"prompt_tokens": 2000, "completion_tokens": 400, "total_tokens": 2400}


def test_graph_run_with_configured_pricing_estimates_cost(settings):
    s = dataclasses.replace(settings, model_pricing_model="test-model", model_price_input_per_mtok=2.0,
                            model_price_output_per_mtok=10.0, model_pricing_source="unit test")
    llm = FakeLLM([respond_text("done", usage=USAGE)])
    cost = run(s, llm).trace.usage["cost"]
    assert cost["status"] == "estimate" and cost["estimated_cost"] == pytest.approx(0.004)


def test_llm_service_keeps_only_reported_usage_and_model_id(settings):
    def completion(usage):
        message = SimpleNamespace(content="hi", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")], usage=usage,
                               model="claude-reported-id")

    client = MagicMock()
    service = LLMService(settings, client=client)
    client.chat.completions.create.return_value = completion(None)
    response = service.chat([{"role": "user", "content": "x"}])
    assert response.usage is None and response.response_model == "claude-reported-id"
    client.chat.completions.create.return_value = completion(SimpleNamespace(prompt_tokens=7, completion_tokens=None,
                                                                             total_tokens=None))
    assert service.chat([{"role": "user", "content": "x"}]).usage == {"prompt_tokens": 7}


# ====================== 4. Answer grounding ======================

def nav_call(code=102000, name="HDFC Large Cap Fund - Regular Plan - Growth Option", nav="1192.76200",
             date="2026-12-15", period=None):
    data = {"scheme_code": code, "scheme_name": name, "latest_nav": nav, "latest_nav_date": date, "source": "MFapi.in"}
    if period:
        data["period"] = period
    return {"name": "get_mutual_fund_nav", "status": "ok", "result": {"ok": True, "data": data}}


STOCK_CALL = {"name": "get_stock_history", "status": "ok", "result": {"ok": True, "data": {
    "symbol": "RELIANCE.BSE", "latest_close": "1271.0000", "latest_date": "2026-12-15", "start_close": "1236.0000",
    "end_close": "1271.0000", "return_pct": 2.83, "highest_close": "1396.9000", "lowest_close": "1158.5000"}}}
COMPARE_CALL = {"name": "compare_mutual_funds", "status": "ok", "result": {"ok": True, "data": {
    "funds": [{"scheme_code": 102000, "scheme_name": "HDFC Large Cap Fund - Regular Plan - Growth Option",
               "start_nav": "1174.59500", "end_nav": "1192.76200", "return_pct": 1.55, "cagr_pct": 1.55},
              {"scheme_code": 103504, "scheme_name": "SBI Large Cap Fund - Regular Plan - Growth",
               "start_nav": "95.82880", "end_nav": "99.15890", "return_pct": 3.48, "cagr_pct": 3.48}],
    "return_spread_pct_points": 1.93}}}


def statuses(report):
    return [(i["text"], i["status"]) for i in report["items"] if i["kind"] != "date"]


def test_correct_nav_is_verified():
    report = check_answer("HDFC Large Cap Fund's latest NAV is ₹1192.762 (2026-12-15).", [nav_call()])
    assert statuses(report) == [("₹1192.762", "verified")] and report["potential_mismatch"] == 0
    assert report["items"][0]["status"] == "verified"  # the date is in the evidence too


def test_incorrect_nav_is_a_potential_mismatch():
    report = check_answer("HDFC Large Cap Fund's latest NAV is ₹1,129.76.", [nav_call()])
    assert statuses(report) == [("₹1,129.76", "potential_mismatch")]
    assert report["items"][0]["reason"] == "no_matching_value" and report["items"][0]["entities"] == ["102000"]


@pytest.mark.parametrize("figure", ["₹1,192.76", "₹1192.8", "Rs. 1193", "NAV 1192.76200", "INR 1,192.762"])
def test_rounded_nav_is_not_a_mismatch(figure):
    report = check_answer(f"HDFC Large Cap Fund: {figure}", [nav_call()])
    assert report["verified"] == 1 and report["potential_mismatch"] == 0


def test_truncated_nav_is_accepted_but_wrong_rounding_is_flagged():
    call = nav_call(nav="99.15890")
    assert check_answer("The NAV is ₹99.15.", [call])["verified"] == 1        # truncation
    assert check_answer("The NAV is ₹99.17.", [call])["potential_mismatch"] == 1


def test_stock_prices_correct_and_incorrect():
    good = check_answer("RELIANCE closed at ₹1,271.00; the highest close was 1396.90.", [STOCK_CALL])
    assert good["verified"] == 2 and good["potential_mismatch"] == 0
    bad = check_answer("RELIANCE.BSE closed at ₹1,217.00.", [STOCK_CALL])
    assert statuses(bad) == [("₹1,217.00", "potential_mismatch")]


def test_percentage_returns():
    call = nav_call(period={"return_pct": 3.48, "cagr_pct": 1.07})
    report = check_answer("HDFC Large Cap Fund returned 3.48% (about 3.5%), a CAGR of 1.07 percent.", [call])
    assert report["verified"] == 3 and report["potential_mismatch"] == 0
    wrong = check_answer("HDFC Large Cap Fund returned 4.38% over the year.", [call])
    assert statuses(wrong) == [("4.38%", "potential_mismatch")]
    falling = nav_call(period={"return_pct": -2.1})
    assert check_answer("HDFC Large Cap Fund fell 2.1% over the year.", [falling])["verified"] == 1
    assert check_answer("HDFC Large Cap Fund returned -2.10%.", [falling])["verified"] == 1


def test_unrelated_numbers_are_not_flagged():
    answer = ("1. HDFC Large Cap Fund (scheme code 102000) launched in 2006; its NAV is ₹1192.76.\n"
              "2. The data covers 62 trading days and 4.50 years of history.\n"
              "3. Its NAV has 5 decimal places in 2026.")
    report = check_answer(answer, [nav_call()])
    assert statuses(report) == [("₹1192.76", "verified")]


def test_explanatory_examples_are_unverifiable_not_mismatches():
    answer = "NAV is the price per unit. For example, if the NAV is ₹25.50, ₹1,000 buys about 39.22 units."
    report = check_answer(answer, [nav_call()])
    assert report["potential_mismatch"] == 0 and {i["reason"] for i in report["items"]} == {"explanatory_example"}


def test_figures_without_evidence_are_unverifiable():
    report = check_answer("HDFC Large Cap Fund's NAV is ₹1192.76 and it returned 3.48%.", [])
    assert report["potential_mismatch"] == 0 and report["unverifiable"] == 2
    assert {i["reason"] for i in report["items"]} == {"no_evidence"}
    failed = [{"name": "get_mutual_fund_nav", "status": "error", "result": {"ok": False, "error": {"type": "timeout"}}}]
    assert check_answer("The NAV is ₹1192.76.", failed)["unverifiable"] == 1


def test_ambiguous_association_is_unverifiable_and_wrong_fund_is_flagged():
    ambiguous = check_answer("One of them ended at a NAV of ₹150.25.", [COMPARE_CALL])
    assert statuses(ambiguous) == [("₹150.25", "unverifiable")]
    assert ambiguous["items"][0]["reason"] == "ambiguous_association"
    unknown_but_present = check_answer("One of them ended at a NAV of ₹99.1589.", [COMPARE_CALL])
    assert unknown_but_present["verified"] == 1
    swapped = check_answer("SBI Large Cap Fund returned 1.55% over the year.", [COMPARE_CALL])
    assert statuses(swapped) == [("1.55%", "potential_mismatch")]
    assert swapped["items"][0]["reason"] == "matches_other_entity"


def test_real_comparison_answer_has_no_false_mismatch():
    """Day 1 GD06 answer shape: table + bullets that name no fund (a false positive during development)."""
    answer = ("| Fund | Start NAV (2025-12-15) | End NAV (2026-12-15) | Return |\n|---|---|---|---|\n"
              "| HDFC Large Cap Fund - Regular Plan - Growth | 1174.595 | 1192.762 | 1.55% |\n"
              "| SBI Large Cap Fund - Regular Plan - Growth | 95.8288 | 99.1589 | 3.48% |\n\n"
              "- SBI Large Cap Fund returned more over this period. The gap was 1.93 percentage points.\n"
              "- The period is only one year, so the CAGR equals the return (1.55% and 3.48%).")
    report = check_answer(answer, [COMPARE_CALL])
    assert report["potential_mismatch"] == 0 and report["verified"] >= 9


def test_grounding_is_in_the_trace_and_never_changes_the_answer(settings, logs):
    def answer(messages):
        return respond_text("HDFC Large Cap Fund's latest NAV is ₹9999.99.")(messages)

    # Day 5 made block_confirmed the default; this test covers the warn policy, which is unchanged.
    warn = dataclasses.replace(settings, grounding_policy="warn")
    result = run(warn, FakeLLM([respond_tools(nav(102000, "n1")), answer]))
    assert result.status == "completed" and result.final_answer == "HDFC Large Cap Fund's latest NAV is ₹9999.99."
    grounding = result.trace.to_dict()["summary"]["grounding"]
    assert grounding["status"] == "checked" and grounding["potential_mismatch"] == 1
    assert "heuristic" in grounding["method"] and "not a full factual verification" in grounding["method"]
    warning = [line for line in logs() if line["event"] == "grounding_check"]
    assert warning and warning[0]["level"] == "WARNING" and warning[0]["potential_mismatch"] == 1


def test_grounding_is_skipped_for_runs_without_a_model_answer(settings):
    s = dataclasses.replace(settings, max_context_tokens=100)
    grounding = run(s, FakeLLM([])).trace.grounding
    assert grounding == {"status": "skipped", "reason": "context_limit_exceeded", "figures_checked": 0,
                         "verified": 0, "potential_mismatch": 0, "unverifiable": 0}


# ====================== 5. Trace summary and backward compatibility ======================

def test_trace_summary_contains_one_copy_of_each_section(settings):
    result = run(settings, FakeLLM([respond_tools(nav(102000, "n1"), usage=USAGE), respond_text("ok", usage=USAGE)]))
    data = result.trace.to_dict()
    summary = data["summary"]
    assert {"model_call_count", "tool_call_count", "token_usage", "execution", "usage", "context", "grounding"} <= set(summary)
    for name in ("execution", "usage", "context", "grounding"):
        assert name not in data  # saved once, under summary
    assert summary["usage"]["model_calls"] == summary["model_call_count"] == 2
    assert summary["execution"]["final_status"] == "completed"
    text = result.trace.render_text()
    assert "Usage: model=test-model" in text and "Context: peak ~" in text and "Grounding (heuristic, warn-only)" in text


def test_week1_trace_format_is_unchanged_for_raw_loop():
    trace = RunTrace(question="q", model="m")
    trace.record_model_call(ModelCallRecord(iteration=1, latency_ms=5, finish_reason="stop", usage="unavailable",
                                            requested_tools=[], content_preview="hi"))
    data = trace.to_dict()
    assert set(data["summary"]) == {"model_call_count", "tool_call_count", "total_model_latency_ms",
                                    "total_tool_latency_ms", "token_usage"}
    assert data["model_calls"][0]["response_model"] is None and "_legacy_logging" not in data


def test_eval_metrics_copy_trace_summary(settings):
    from evals import run_evals as sys_path_ok
    result = run(settings, FakeLLM([respond_tools(nav(102000, "n1"), usage=USAGE), respond_text("ok", usage=USAGE)]))
    metrics = sys_path_ok.run_metrics(result.trace)
    assert metrics["input_tokens"] == 2000 and metrics["output_tokens"] == 400 and metrics["cache_hits"] == 0
    assert metrics["cost_status"] == "unavailable" and metrics["grounding_status"] == "checked"
    runs = [{"id": "X", "outcome": "PASS", "seconds": 1.0, "metrics": metrics, "token_usage": result.trace.token_usage,
             "actual": {"status": "completed", "tool_sequence": ["a"]}}] * 2
    stats = sys_path_ok.metric_stats(runs)
    assert stats["input_tokens_mean"] == 2000 and stats["distinct_tool_sequences"] == 1 and stats["model_calls"] == 2

