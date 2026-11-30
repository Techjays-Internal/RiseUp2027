"""Agent loop tests with a scripted fake LLM and mocked MFapi HTTP.

The fake LLM reads the conversation it receives (including tool results), so
these tests verify that the loop maintains history correctly and that data from
one tool result can be used by the next tool call.
"""

import json
from unittest.mock import MagicMock, patch

import openai
import pytest

from agent.agent_loop import run_agent
from services.llm_service import LLMResponse, LLMService, LLMServiceError, ToolCallRequest
from tests.conftest import fake_http_response
from tools.tool_registry import build_default_registry

HTTP_PATCH = "tools.mutual_fund_tools.requests.get"

SEARCH_HDFC = [
    {"schemeCode": 102000, "schemeName": "HDFC Large Cap Fund - Regular Plan - Growth Option"},
    {"schemeCode": 119018, "schemeName": "HDFC Large Cap Fund - Direct Plan - Growth Option"},
]
NAV_102000 = {
    "meta": {"fund_house": "HDFC Mutual Fund", "scheme_code": 102000,
             "scheme_name": "HDFC Large Cap Fund - Regular Plan - Growth Option"},
    "data": [{"date": "01-12-2026", "nav": "1234.56700"}],
    "status": "SUCCESS",
}


class FakeLLM:
    """Each step is a callable(messages) -> LLMResponse, consumed in order."""

    def __init__(self, steps):
        self.steps = list(steps)
        self.received: list[list[dict]] = []

    def chat(self, messages, tools=None):
        self.received.append(json.loads(json.dumps(messages)))  # snapshot
        if not self.steps:
            raise AssertionError("FakeLLM called more times than scripted")
        return self.steps.pop(0)(messages)


def tool_call(name, args, call_id="call_1"):
    return ToolCallRequest(id=call_id, name=name, arguments=json.dumps(args))


def respond_tools(*calls, usage=None):
    return lambda messages: LLMResponse(
        content=None, tool_calls=list(calls), finish_reason="tool_calls", usage=usage, latency_ms=10
    )


def respond_text(text, usage=None):
    return lambda messages: LLMResponse(content=text, finish_reason="stop", usage=usage, latency_ms=10)


def last_tool_result(messages):
    return json.loads([m for m in messages if m["role"] == "tool"][-1]["content"])


def http_router(url, params=None, timeout=None):
    if url.endswith("/mf/search"):
        q = params["q"].lower()
        return fake_http_response(json_data=SEARCH_HDFC if "hdfc" in q else [])
    if url.endswith("/mf/102000/latest"):
        return fake_http_response(json_data=NAV_102000)
    return fake_http_response(json_data={"meta": {}, "data": [], "status": "SUCCESS"})


@pytest.fixture
def registry(settings):
    return build_default_registry(settings)


def run(llm, registry, question="q", max_iterations=5):
    return run_agent(question, llm, registry, model_name="test-model", max_iterations=max_iterations)


# Test 4: general question, no tools
def test_general_question_answers_without_tools(registry):
    llm = FakeLLM([respond_text("A mutual fund pools money from many investors.")])
    with patch(HTTP_PATCH) as get:
        result = run(llm, registry, "What is a mutual fund?")

    assert result.status == "completed"
    assert "pools money" in result.final_answer
    assert result.trace.tool_call_count == 0
    assert result.trace.model_call_count == 1
    get.assert_not_called()
    # tool definitions were offered; the model chose not to use them
    assert llm.received[0][0]["role"] == "system"
    assert llm.received[0][1] == {"role": "user", "content": "What is a mutual fund?"}


# Test 1: search
def test_search_then_answer_uses_tool_data(registry):
    def answer_from_results(messages):
        result = last_tool_result(messages)
        names = ", ".join(f"{r['scheme_name']} ({r['scheme_code']})" for r in result["data"]["results"])
        return LLMResponse(content=f"Found: {names}", finish_reason="stop", latency_ms=5)

    llm = FakeLLM([respond_tools(tool_call("search_mutual_funds", {"query": "HDFC"})), answer_from_results])
    with patch(HTTP_PATCH, side_effect=http_router):
        result = run(llm, registry, "Find HDFC mutual funds.")

    assert result.status == "completed"
    assert "102000" in result.final_answer
    assert [t.name for t in result.trace.tool_calls] == ["search_mutual_funds"]
    # history sent on the second call: system, user, assistant(tool_calls), tool
    roles = [m["role"] for m in llm.received[1]]
    assert roles == ["system", "user", "assistant", "tool"]
    assert llm.received[1][2]["tool_calls"][0]["function"]["name"] == "search_mutual_funds"
    assert llm.received[1][3]["tool_call_id"] == "call_1"


# Tests 2 & 3: search -> nav, second call uses the code from the first result
def test_multi_step_search_then_nav(registry):
    def call_nav_with_found_code(messages):
        code = last_tool_result(messages)["data"]["results"][0]["scheme_code"]
        return LLMResponse(
            content=None,
            tool_calls=[tool_call("get_mutual_fund_nav", {"scheme_code": code}, "call_2")],
            finish_reason="tool_calls", latency_ms=5,
        )

    def answer_with_nav(messages):
        data = last_tool_result(messages)["data"]
        return LLMResponse(content=f"NAV is {data['nav']} as of {data['nav_date']} (MFapi.in)",
                           finish_reason="stop", latency_ms=5)

    llm = FakeLLM([
        respond_tools(tool_call("search_mutual_funds", {"query": "HDFC Large Cap"})),
        call_nav_with_found_code,
        answer_with_nav,
    ])
    with patch(HTTP_PATCH, side_effect=http_router):
        result = run(llm, registry, "Find HDFC Large Cap Fund and tell me its latest NAV.")

    assert result.status == "completed"
    assert [t.name for t in result.trace.tool_calls] == ["search_mutual_funds", "get_mutual_fund_nav"]
    first_code = result.trace.tool_calls[0].result["data"]["results"][0]["scheme_code"]
    assert result.trace.tool_calls[1].arguments == {"scheme_code": first_code}
    assert "1234.56700" in result.final_answer and "01-12-2026" in result.final_answer
    assert result.trace.model_call_count == 3


def test_multiple_tool_calls_in_one_turn(registry):
    llm = FakeLLM([
        respond_tools(
            tool_call("search_mutual_funds", {"query": "HDFC"}, "a"),
            tool_call("get_mutual_fund_nav", {"scheme_code": 102000}, "b"),
        ),
        respond_text("done"),
    ])
    with patch(HTTP_PATCH, side_effect=http_router):
        result = run(llm, registry)

    assert result.status == "completed"
    assert result.trace.tool_call_count == 2
    tool_messages = [m for m in llm.received[1] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_messages] == ["a", "b"]
    assert all(tc.iteration == 1 for tc in result.trace.tool_calls)


# Test 5: empty search, no invented scheme
def test_empty_search_result_is_passed_to_model(registry):
    def report_nothing(messages):
        data = last_tool_result(messages)["data"]
        assert data["count"] == 0
        return LLMResponse(content="No matching scheme was found.", finish_reason="stop", latency_ms=5)

    llm = FakeLLM([respond_tools(tool_call("search_mutual_funds", {"query": "Zzqx Imaginary Fund"})), report_nothing])
    with patch(HTTP_PATCH, side_effect=http_router):
        result = run(llm, registry)

    assert result.status == "completed"
    assert [t.name for t in result.trace.tool_calls] == ["search_mutual_funds"]
    assert result.trace.tool_calls[0].status == "ok"


def test_unknown_tool_error_is_fed_back_and_loop_continues(registry):
    def check_error(messages):
        result = last_tool_result(messages)
        assert result["error"]["type"] == "unknown_tool"
        return LLMResponse(content="I cannot do that.", finish_reason="stop", latency_ms=5)

    llm = FakeLLM([respond_tools(tool_call("buy_stock", {"symbol": "TCS"})), check_error])
    with patch(HTTP_PATCH) as get:
        result = run(llm, registry)

    get.assert_not_called()
    assert result.status == "completed"
    assert result.trace.tool_calls[0].status == "error"
    assert any("unknown_tool" in e for e in result.trace.errors)


def test_invalid_arguments_are_not_executed(registry):
    llm = FakeLLM([
        respond_tools(tool_call("get_mutual_fund_nav", {"scheme_code": "not-a-number"})),
        respond_text("Invalid code."),
    ])
    with patch(HTTP_PATCH) as get:
        result = run(llm, registry)

    get.assert_not_called()
    assert result.trace.tool_calls[0].result["error"]["type"] == "invalid_arguments"


def test_tool_api_error_is_fed_back(registry):
    llm = FakeLLM([
        respond_tools(tool_call("get_mutual_fund_nav", {"scheme_code": 1})),
        respond_text("That scheme code was not found."),
    ])
    with patch(HTTP_PATCH, side_effect=http_router):
        result = run(llm, registry)

    assert result.status == "completed"
    assert result.trace.tool_calls[0].result["error"]["type"] == "not_found"


def test_max_iterations_stops_the_loop(registry):
    steps = [respond_tools(tool_call("search_mutual_funds", {"query": "HDFC"}, f"c{i}")) for i in range(10)]
    llm = FakeLLM(steps)
    with patch(HTTP_PATCH, side_effect=http_router):
        result = run(llm, registry, max_iterations=5)

    assert result.status == "max_iterations_reached"
    assert result.trace.model_call_count == 5
    assert len(llm.steps) == 5  # remaining scripted steps were never used
    assert "5 steps" in result.final_answer


def test_model_error_stops_cleanly(registry):
    def fail(messages):
        raise LLMServiceError("gateway down")

    result = run(FakeLLM([fail]), registry)
    assert result.status == "model_error"
    assert "gateway down" in result.final_answer
    assert result.trace.errors


def test_empty_model_response(registry):
    result = run(FakeLLM([respond_text("   ")]), registry)
    assert result.status == "empty_response"


def test_trace_usage_unavailable_vs_summed(registry):
    no_usage = run(FakeLLM([respond_text("hi")]), registry)
    assert no_usage.trace.token_usage == "unavailable"

    usage = {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}
    with_usage = run(FakeLLM([respond_text("hi", usage=usage)]), registry)
    assert with_usage.trace.token_usage == usage

    text = with_usage.trace.render_text()
    assert with_usage.trace.run_id in text and "total=12" in text
    as_dict = with_usage.trace.to_dict()
    assert as_dict["summary"]["model_call_count"] == 1
    assert as_dict["final_answer"] == "hi"


# ---------- LLMService (OpenAI SDK mocked) ----------

def _sdk_completion(content=None, tool_calls=None, usage=True):
    message = MagicMock(content=content, tool_calls=tool_calls)
    completion = MagicMock(choices=[MagicMock(message=message, finish_reason="stop")])
    completion.usage = MagicMock(prompt_tokens=5, completion_tokens=1, total_tokens=6) if usage else None
    return completion


def test_llm_service_parses_tool_calls_and_usage(settings):
    tc = MagicMock(id="call_x")
    tc.function.name = "search_mutual_funds"
    tc.function.arguments = '{"query": "HDFC"}'
    client = MagicMock()
    client.chat.completions.create.return_value = _sdk_completion(tool_calls=[tc])

    response = LLMService(settings, client=client).chat([{"role": "user", "content": "x"}], tools=[{"t": 1}])

    kwargs = client.chat.completions.create.call_args.kwargs
    assert kwargs["model"] == "test-model" and kwargs["tools"] == [{"t": 1}]
    assert response.tool_calls == [ToolCallRequest("call_x", "search_mutual_funds", '{"query": "HDFC"}')]
    assert response.usage == {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6}


def test_llm_service_missing_usage_is_none(settings):
    client = MagicMock()
    client.chat.completions.create.return_value = _sdk_completion(content="hi", usage=False)
    assert LLMService(settings, client=client).chat([]).usage is None


def test_llm_service_wraps_connection_errors(settings):
    client = MagicMock()
    client.chat.completions.create.side_effect = openai.APIConnectionError(request=MagicMock())
    with pytest.raises(LLMServiceError, match="subAPI"):
        LLMService(settings, client=client).chat([])
