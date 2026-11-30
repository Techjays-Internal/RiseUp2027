"""LangGraph agent tests: scripted fake LLM + mocked MFapi HTTP, real research registry."""

import json
from datetime import date, timedelta
from unittest.mock import patch

import pytest

from agent.graph_agent import run_graph_agent
from services.llm_service import LLMResponse, LLMServiceError
from tests.conftest import fake_http_response
from tests.test_agent_loop import FakeLLM, last_tool_result, respond_text, respond_tools, tool_call
from tools.tool_registry import build_research_registry

HTTP = "tools.mutual_fund_tools.requests.get"
TODAY = date(2026, 12, 3)


def history(name, start_nav, days=800, step=0.05, last=date(2026, 12, 2)):
    rows = [{"date": (last - timedelta(days=i)).strftime("%d-%m-%Y"), "nav": f"{start_nav + step * (days - i):.5f}"}
            for i in range(days)]
    return {"meta": {"scheme_name": name, "fund_house": "Test AMC"}, "data": rows, "status": "SUCCESS"}


BODIES = {
    "/mf/102000": history("HDFC Large Cap Fund - Regular Plan - Growth Option", 1000.0),
    "/mf/103504": history("SBI Large Cap Fund - Regular Plan - Growth", 90.0, step=0.01),
}


def router(url, params=None, timeout=None):
    if url.endswith("/mf/search"):
        q = params["q"].lower()
        if "hdfc" in q:
            return fake_http_response(json_data=[{"schemeCode": 102000, "schemeName": BODIES["/mf/102000"]["meta"]["scheme_name"]}])
        if "sbi" in q:
            return fake_http_response(json_data=[{"schemeCode": 103504, "schemeName": BODIES["/mf/103504"]["meta"]["scheme_name"]}])
        return fake_http_response(json_data=[])
    for suffix, body in BODIES.items():
        if url.endswith(suffix):
            return fake_http_response(json_data=body)
    return fake_http_response(json_data={"meta": {}, "data": [], "status": "SUCCESS"})


@pytest.fixture
def run(settings):
    def _run(llm, question="q", **kwargs):
        with patch(HTTP, side_effect=router):
            return run_graph_agent(question, settings=settings, llm=llm, registry=build_research_registry(settings),
                                   today=TODAY, **kwargs)
    return _run


def test_general_question_no_tools(run):
    llm = FakeLLM([respond_text("A mutual fund pools money from many investors.")])
    result = run(llm, "What is a mutual fund?")
    assert result.status == "completed"
    assert result.trace.tool_call_count == 0
    assert [s["node"] for s in result.trace.steps] == ["call_model"]
    assert result.trace.agent == "langgraph" and result.trace.framework.startswith("langgraph ")
    assert "Today's date is 2026-12-03" in llm.received[0][0]["content"]
    assert len(llm.received[0]) == 2  # system + user


def test_search_then_nav_uses_code_from_search(run):
    def nav_for_found_code(messages):
        code = last_tool_result(messages)["data"]["results"][0]["scheme_code"]
        return LLMResponse(content=None, tool_calls=[tool_call("get_mutual_fund_nav", {"scheme_code": code}, "c2")],
                           finish_reason="tool_calls", latency_ms=1)

    def answer(messages):
        d = last_tool_result(messages)["data"]
        return LLMResponse(content=f"NAV {d['latest_nav']} on {d['latest_nav_date']} (MFapi.in)",
                           finish_reason="stop", latency_ms=1)

    llm = FakeLLM([respond_tools(tool_call("search_mutual_funds", {"query": "HDFC Large Cap"})),
                   nav_for_found_code, answer])
    result = run(llm)
    assert result.status == "completed"
    assert [t.name for t in result.trace.tool_calls] == ["search_mutual_funds", "get_mutual_fund_nav"]
    assert result.trace.tool_calls[1].arguments == {"scheme_code": 102000}
    assert "2026-12-02" in result.final_answer
    assert [s["node"] for s in result.trace.steps] == ["call_model", "run_tools", "call_model", "run_tools", "call_model"]


def test_parallel_searches_then_compare(run):
    def compare(messages):
        codes = [json.loads(m["content"])["data"]["results"][0]["scheme_code"] for m in messages if m["role"] == "tool"]
        return LLMResponse(content=None, finish_reason="tool_calls", latency_ms=1, tool_calls=[
            tool_call("compare_mutual_funds", {"scheme_codes": codes, "period": "1y"}, "c3")])

    def answer(messages):
        funds = last_tool_result(messages)["data"]["funds"]
        return LLMResponse(content="; ".join(f"{f['scheme_code']}: {f['return_pct']}%" for f in funds),
                           finish_reason="stop", latency_ms=1)

    llm = FakeLLM([
        respond_tools(tool_call("search_mutual_funds", {"query": "HDFC"}, "a"),
                      tool_call("search_mutual_funds", {"query": "SBI"}, "b")),
        compare, answer,
    ])
    result = run(llm)
    compare_call = result.trace.tool_calls[2]
    assert compare_call.name == "compare_mutual_funds" and compare_call.arguments["scheme_codes"] == [102000, 103504]
    data = compare_call.result["data"]
    assert data["common_range"] == {"start_date": "2025-12-02", "end_date": "2026-12-02"}
    for fund in data["funds"]:
        assert f"{fund['return_pct']}%" in result.final_answer


def test_invalid_and_unknown_tool_calls_are_fed_back(run):
    def check(messages):
        results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        assert [r["error"]["type"] for r in results] == ["invalid_arguments", "unknown_tool", "invalid_arguments"]
        return LLMResponse(content="Could not do that.", finish_reason="stop", latency_ms=1)

    llm = FakeLLM([respond_tools(
        tool_call("compare_mutual_funds", {"scheme_codes": [102000], "period": "1y"}, "a"),
        tool_call("buy_stock", {"symbol": "TCS"}, "b"),
        tool_call("get_mutual_fund_nav", {"scheme_code": 102000, "period": "10y"}, "c"),
    ), check])
    result = run(llm)
    assert result.status == "completed"
    assert all(t.status == "error" for t in result.trace.tool_calls)


def test_step_limit_stops_the_graph(run):
    llm = FakeLLM([respond_tools(tool_call("search_mutual_funds", {"query": "HDFC"}, f"c{i}")) for i in range(10)])
    result = run(llm, max_model_calls=3)
    assert result.status == "max_iterations_reached"
    assert result.trace.model_call_count == 3
    assert result.trace.steps[-1]["node"] == "stop_at_limit"
    assert "3 steps" in result.final_answer


def test_model_error(run):
    def fail(messages):
        raise LLMServiceError("gateway down")
    result = run(FakeLLM([fail]))
    assert result.status == "model_error"
    assert "gateway down" in result.final_answer


def test_trace_saved_as_json(run, settings):
    result = run(FakeLLM([respond_text("hi", usage={"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4})]))
    saved = json.loads((settings.trace_dir / f"{result.trace.run_id}.json").read_text())
    assert saved["agent"] == "langgraph"
    assert saved["steps"][0]["node"] == "call_model"
    assert saved["summary"]["token_usage"] == {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4}
    assert saved["final_answer"] == "hi" and saved["wall_ms"] is not None


def test_no_trace_file_when_disabled(run, settings):
    result = run(FakeLLM([respond_text("hi")]), save_trace=False)
    assert not (settings.trace_dir / f"{result.trace.run_id}.json").exists()
