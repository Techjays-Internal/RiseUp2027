"""Week 2 Day 2: tool validation, guardrails, timeouts, retries and graceful failure.

Offline and deterministic: HTTP is mocked (tools.*.requests.get), the model is a scripted
FakeLLM or a mocked OpenAI client. No live provider or model credits are used.
"""

import dataclasses
import json
from unittest.mock import MagicMock, patch

import openai
import pytest
import requests

from agent.graph_agent import run_graph_agent
from services.llm_service import LLMService, LLMServiceError
from tests.conftest import fake_http_response
from tests.test_agent_loop import FakeLLM, respond_text, respond_tools, tool_call
from tests.test_graph_agent import history
from tools.mutual_fund_tools import MutualFundTools
from tools.stock_tools import StockTools
from tools.tool_registry import MAX_ARGUMENT_CHARS, FailedCallGuard, build_research_registry

MF_HTTP = "tools.mutual_fund_tools.requests.get"
AV_HTTP = "tools.stock_tools.requests.get"
SECRET = "AV-SECRET-KEY-999"


@pytest.fixture
def registry(settings):
    return build_research_registry(dataclasses.replace(settings, alpha_vantage_api_key=SECRET,
                                                       alpha_vantage_base_url="https://av.test"))


def execute(registry, name, args, http=None, target=MF_HTTP):
    raw = args if isinstance(args, str) else json.dumps(args)
    with patch(target, side_effect=http or (lambda *a, **k: pytest.fail("no HTTP call expected"))) as get:
        execution = registry.execute(name, raw)
    return execution, get


def search_ok(*args, **kwargs):
    return fake_http_response(json_data=[{"schemeCode": 102000, "schemeName": "HDFC Large Cap Fund - Growth"}])


def error_of(execution):
    assert execution.ok is False
    return execution.result["error"]


# ====================== 1. Allowlist and argument validation ======================

def test_valid_arguments_are_trimmed_and_executed(registry):
    execution, get = execute(registry, "search_mutual_funds", {"query": "  HDFC Large Cap  "}, search_ok)
    assert execution.ok and execution.validation == "passed"
    assert execution.arguments == {"query": "HDFC Large Cap"}
    assert get.call_args.kwargs["params"] == {"q": "HDFC Large Cap"}


def test_unknown_tool_rejected_without_execution(registry):
    execution, _ = execute(registry, "os.system", {"cmd": "rm -rf /"})
    error = error_of(execution)
    assert error["type"] == "unknown_tool" and error["category"] == "validation" and error["retryable"] is False
    assert execution.validation == "not_run"


def test_registry_refuses_to_register_invalid_tools():
    from tools.tool_registry import ToolRegistry
    registry = ToolRegistry()
    with pytest.raises(ValueError):
        registry.register({"function": {"name": "bad name!", "parameters": {"type": "object"}}}, lambda: {})
    with pytest.raises(ValueError):
        registry.register({"function": {"name": "ok_name", "parameters": {"type": "object"}}}, "not callable")


@pytest.mark.parametrize("tool,args,argument", [
    ("search_mutual_funds", {}, "query"),                                        # missing required
    ("search_mutual_funds", {"query": 123}, "query"),                            # wrong type
    ("search_mutual_funds", {"query": "   "}, "query"),                          # blank
    ("search_mutual_funds", {"query": "x" * 121}, "query"),                      # too long
    ("search_mutual_funds", {"query": "HDFC", "limit": 5}, "limit"),             # unexpected argument
    ("get_mutual_fund_nav", {"scheme_code": "abc"}, "scheme_code"),              # invalid format
    ("get_mutual_fund_nav", {"scheme_code": 0}, "scheme_code"),                  # not positive
    ("get_mutual_fund_nav", {"scheme_code": 123456789}, "scheme_code"),          # more than 8 digits
    ("get_mutual_fund_nav", {"scheme_code": True}, "scheme_code"),               # bool is not an integer
    ("get_mutual_fund_nav", {"scheme_code": 102000, "start_date": "01/06/2026"}, "start_date"),  # date format
    ("get_mutual_fund_nav", {"scheme_code": 102000, "period": "10y"}, "period"),  # unsupported period
    ("compare_mutual_funds", {"scheme_codes": [102000, "x"], "period": "1y"}, "scheme_codes"),
    ("get_stock_history", {"symbol": "RELIANCE.BSE", "period": "6m"}, "period"),  # unsupported stock period
    ("get_stock_history", {"symbol": "R" * 40, "period": "1m"}, "symbol"),
])
def test_invalid_arguments_are_rejected_before_any_http_call(registry, tool, args, argument):
    execution, _ = execute(registry, tool, args)
    error = error_of(execution)
    assert error["type"] == "invalid_arguments"
    assert error["category"] == "validation" and error["retryable"] is False
    assert error["argument"] == argument
    assert execution.validation == "failed"


@pytest.mark.parametrize("raw", ['{"query": "HDFC"', "[1, 2]", '"just a string"', "{'query': 'x'}"])
def test_malformed_or_non_object_json_arguments(registry, raw):
    execution, _ = execute(registry, "search_mutual_funds", raw)
    assert error_of(execution)["type"] == "invalid_arguments"


def test_oversized_raw_arguments_rejected(registry):
    raw = json.dumps({"query": "x" * (MAX_ARGUMENT_CHARS + 10)})
    execution, _ = execute(registry, "search_mutual_funds", raw)
    error = error_of(execution)
    assert error["type"] == "invalid_arguments" and "too long" in error["message"]
    assert len(json.dumps(execution.arguments)) < 300  # the trace never stores the huge payload


def test_numeric_code_variants_accepted(registry):
    nav = fake_http_response(json_data=history("HDFC Large Cap Fund", 1000.0, days=10))
    for value in ("102000", 102000.0):
        execution, _ = execute(registry, "get_mutual_fund_nav", {"scheme_code": value}, lambda *a, **k: nav)
        assert execution.ok and execution.arguments["scheme_code"] == 102000


def test_unknown_but_well_formed_scheme_code_reaches_provider_and_is_not_found(registry):
    empty = fake_http_response(json_data={"meta": {}, "data": [], "status": "SUCCESS"})
    execution, get = execute(registry, "get_mutual_fund_nav", {"scheme_code": 99999999}, lambda *a, **k: empty)
    error = error_of(execution)
    assert error["type"] == "not_found" and error["category"] == "data" and error["retryable"] is False
    assert get.call_count == 1


def test_invalid_stock_symbol_rejected_without_http(registry):
    execution, _ = execute(registry, "get_stock_history", {"symbol": "RELIANCE.NS", "period": "1m"}, target=AV_HTTP)
    assert error_of(execution)["type"] == "invalid_arguments"


# ====================== 2. Provider failures through the registry ======================

def test_mfapi_success(registry):
    execution, _ = execute(registry, "search_mutual_funds", {"query": "HDFC"}, search_ok)
    assert execution.ok and execution.result["data"]["results"][0]["scheme_code"] == 102000
    assert len(execution.attempts) == 1 and execution.attempts[0]["outcome"] == "http_200"


def test_mfapi_timeout_retried_then_exhausted(registry):
    execution, get = execute(registry, "search_mutual_funds", {"query": "HDFC"},
                             lambda *a, **k: (_ for _ in ()).throw(requests.Timeout("slow")))
    error = error_of(execution)
    assert error["type"] == "timeout" and error["category"] == "timeout" and error["retryable"] is True
    assert error["attempts"] == 2 and get.call_count == 2
    assert [a["decision"] for a in execution.attempts] == ["retry", "give_up_retries_exhausted"]


def test_mfapi_retry_success_after_temporary_failure(registry):
    responses = iter([fake_http_response(status_code=503), search_ok()])
    execution, get = execute(registry, "search_mutual_funds", {"query": "HDFC"}, lambda *a, **k: next(responses))
    assert execution.ok and get.call_count == 2
    assert [a["outcome"] for a in execution.attempts] == ["http_503", "http_200"]


def test_mfapi_http_429_is_rate_limited_and_retried(registry):
    execution, get = execute(registry, "search_mutual_funds", {"query": "HDFC"},
                             lambda *a, **k: fake_http_response(status_code=429))
    error = error_of(execution)
    assert error["type"] == "rate_limited" and error["category"] == "rate_limit" and error["retryable"] is True
    assert get.call_count == 2


@pytest.mark.parametrize("status", [500, 503])
def test_mfapi_5xx_is_provider_error_and_retryable(registry, status):
    execution, get = execute(registry, "search_mutual_funds", {"query": "HDFC"},
                             lambda *a, **k: fake_http_response(status_code=status))
    error = error_of(execution)
    assert error["type"] == "http_error" and error["category"] == "provider" and error["retryable"] is True
    assert f"HTTP {status}" in error["message"] and get.call_count == 2


def test_mfapi_4xx_is_permanent(registry):
    execution, get = execute(registry, "get_mutual_fund_nav", {"scheme_code": 102000},
                             lambda *a, **k: fake_http_response(status_code=404))
    error = error_of(execution)
    assert error["type"] == "http_error" and error["retryable"] is False and get.call_count == 1


def test_mfapi_malformed_json(registry):
    execution, get = execute(registry, "search_mutual_funds", {"query": "HDFC"},
                             lambda *a, **k: fake_http_response(json_error=True))
    error = error_of(execution)
    assert error["type"] == "unexpected_response" and error["category"] == "provider" and error["retryable"] is False
    assert get.call_count == 1


def test_mfapi_empty_body(registry):
    empty = fake_http_response(json_error=True)
    empty.content = b""
    execution, _ = execute(registry, "search_mutual_funds", {"query": "HDFC"}, lambda *a, **k: empty)
    assert error_of(execution)["type"] == "empty_response"


def test_mfapi_empty_nav_data_is_not_found(registry):
    empty = fake_http_response(json_data={"meta": {"scheme_name": "X"}, "data": [], "status": "SUCCESS"})
    execution, _ = execute(registry, "get_mutual_fund_nav", {"scheme_code": 102000}, lambda *a, **k: empty)
    assert error_of(execution)["type"] == "not_found"


def test_mfapi_nav_rows_without_values_are_not_fabricated(registry):
    body = {"meta": {}, "data": [{"date": "01-12-2026", "nav": "N.A."}, {"date": "bad", "nav": "10"}]}
    execution, _ = execute(registry, "get_mutual_fund_nav", {"scheme_code": 102000},
                           lambda *a, **k: fake_http_response(json_data=body))
    assert error_of(execution)["type"] == "unexpected_response"


def test_mfapi_connection_error_message_hides_exception_text(registry):
    execution, _ = execute(registry, "search_mutual_funds", {"query": "HDFC"},
                           lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("host=10.0.0.5 port=9")))
    error = error_of(execution)
    assert error["type"] == "connection_error" and "10.0.0.5" not in error["message"]


def test_alpha_vantage_http_429_is_rate_limited_and_not_retried_by_default(registry):
    execution, get = execute(registry, "get_stock_history", {"symbol": "RELIANCE.BSE", "period": "1m"},
                             lambda *a, **k: fake_http_response(status_code=429), target=AV_HTTP)
    error = error_of(execution)
    assert error["type"] == "rate_limited" and get.call_count == 1  # ALPHA_VANTAGE_MAX_RETRIES=0
    assert SECRET not in json.dumps(execution.result) + json.dumps(execution.attempts)


def test_alpha_vantage_retries_when_enabled(settings):
    tools = StockTools(dataclasses.replace(settings, alpha_vantage_api_key=SECRET, alpha_vantage_max_retries=1,
                                           alpha_vantage_retry_backoff_seconds=0))
    with patch(AV_HTTP, side_effect=[requests.Timeout(f"apikey={SECRET}"), requests.Timeout(f"apikey={SECRET}")]) as get:
        result = tools.get_stock_history("RELIANCE.BSE", "1m")
    assert result["error"]["type"] == "timeout" and "(2 attempts)" in result["error"]["message"]
    assert get.call_count == 2 and SECRET not in json.dumps(result)


def test_stock_tool_rejects_unsupported_period_directly(settings):
    result = StockTools(dataclasses.replace(settings, alpha_vantage_api_key=SECRET)).get_stock_history(
        "RELIANCE.BSE", "5y")
    assert result["error"]["type"] == "invalid_arguments"


def test_tool_exception_is_contained():
    from tools.definitions import SEARCH_MUTUAL_FUNDS
    from tools.tool_registry import ToolRegistry

    def broken(query):
        raise RuntimeError("boom")

    registry = ToolRegistry()
    registry.register(SEARCH_MUTUAL_FUNDS, broken)
    error = error_of(registry.execute("search_mutual_funds", '{"query": "HDFC"}'))
    assert error["type"] == "tool_exception" and error["category"] == "internal" and error["retryable"] is False


def test_tool_returning_wrong_shape_is_not_treated_as_success():
    from tools.definitions import SEARCH_MUTUAL_FUNDS
    from tools.tool_registry import ToolRegistry

    registry = ToolRegistry()
    registry.register(SEARCH_MUTUAL_FUNDS, lambda query: {"nav": "123.45"})  # no ok/error envelope
    assert error_of(registry.execute("search_mutual_funds", '{"query": "HDFC"}'))["type"] == "tool_exception"


# ====================== 3. FailedCallGuard ======================

def test_guard_blocks_repeat_of_permanent_failure(registry):
    guard = FailedCallGuard()
    raw = '{"scheme_code": 99999999}'
    empty = fake_http_response(json_data={"meta": {}, "data": [], "status": "SUCCESS"})
    with patch(MF_HTTP, return_value=empty) as get:
        first = registry.execute("get_mutual_fund_nav", raw)
        guard.record("get_mutual_fund_nav", raw, first)
        blocked = guard.check("get_mutual_fund_nav", '{ "scheme_code" : 99999999 }')  # same call, other spacing
    assert get.call_count == 1
    assert blocked.result["error"]["type"] == "repeated_call_blocked"
    assert blocked.result["error"]["previous_error"] == "not_found"
    assert blocked.result["error"]["category"] == "guardrail"


def test_guard_allows_one_repeat_of_transient_failure(registry):
    guard = FailedCallGuard()
    raw = '{"query": "HDFC"}'
    with patch(MF_HTTP, side_effect=requests.Timeout()):
        for _ in range(2):
            assert guard.check("search_mutual_funds", raw) is None
            guard.record("search_mutual_funds", raw, registry.execute("search_mutual_funds", raw))
    assert guard.check("search_mutual_funds", raw).result["error"]["type"] == "repeated_call_blocked"
    assert guard.check("search_mutual_funds", '{"query": "HDFC Large Cap"}') is None  # different call is fine


# ====================== 4. LLMService: model endpoint failures ======================

def _client(side_effect=None, return_value=None):
    client = MagicMock()
    client.chat.completions.create.side_effect = side_effect
    client.chat.completions.create.return_value = return_value
    return client


def _status_error(cls, status):
    resp = MagicMock(status_code=status, headers={})
    return cls(f"HTTP {status} from https://gateway.internal/v1 key=sk-secret", response=resp, body=None)


@pytest.mark.parametrize("exc,error_type", [
    (openai.APITimeoutError(request=MagicMock()), "model_timeout"),
    (openai.APIConnectionError(request=MagicMock()), "model_unavailable"),
    (_status_error(openai.RateLimitError, 429), "model_rate_limited"),
    (_status_error(openai.InternalServerError, 503), "model_server_error"),
    (_status_error(openai.BadRequestError, 400), "model_http_error"),
])
def test_llm_failures_are_classified_with_safe_messages(settings, exc, error_type):
    with pytest.raises(LLMServiceError) as info:
        LLMService(settings, client=_client(side_effect=exc)).chat([])
    assert info.value.error_type == error_type
    assert info.value.latency_ms is not None
    assert "sk-secret" not in str(info.value) and "gateway.internal" not in str(info.value)


def test_llm_timeout_configuration(settings):
    service = LLMService(dataclasses.replace(settings, llm_timeout_seconds=42, llm_connect_timeout_seconds=3))
    assert service.client.timeout.read == 42 and service.client.timeout.connect == 3
    assert service.client.max_retries == 0  # no SDK retries on top of anything else


@pytest.mark.parametrize("completion", [
    MagicMock(choices=[MagicMock(message=None, finish_reason="stop")]),
    MagicMock(choices=[]),
    object(),
])
def test_llm_malformed_completion_is_model_bad_response(settings, completion):
    with pytest.raises(LLMServiceError) as info:
        LLMService(settings, client=_client(return_value=completion)).chat([])
    assert info.value.error_type == "model_bad_response"


def test_llm_tool_call_ids_are_made_unique(settings):
    calls = []
    for call_id in ("dup", "dup", None):
        tc = MagicMock(id=call_id)
        tc.function.name = "search_mutual_funds"
        tc.function.arguments = '{"query": "x"}'
        calls.append(tc)
    message = MagicMock(content=None, tool_calls=calls)
    completion = MagicMock(choices=[MagicMock(message=message, finish_reason="tool_calls")], usage=None)
    response = LLMService(settings, client=_client(return_value=completion)).chat([])
    ids = [tc.id for tc in response.tool_calls]
    assert len(set(ids)) == 3 and ids[0] == "dup"


# ====================== 5. Agent behaviour on failures (LangGraph) ======================

def router(url, params=None, timeout=None):
    if url.endswith("/mf/search"):
        return search_ok()
    if url.endswith("/mf/102000"):
        return fake_http_response(json_data=history("HDFC Large Cap Fund", 1000.0, days=30))
    if url.endswith("/mf/111111"):
        raise requests.Timeout("slow")
    return fake_http_response(json_data={"meta": {}, "data": [], "status": "SUCCESS"})


@pytest.fixture
def run_graph(settings):
    def _run(llm, http=router, **kwargs):
        with patch(MF_HTTP, side_effect=http) as get:
            result = run_graph_agent("q", settings=settings, llm=llm, registry=build_research_registry(settings),
                                     **kwargs)
        result.http_calls = get.call_count
        return result
    return _run


def _tool_results(messages):
    return {m["tool_call_id"]: json.loads(m["content"]) for m in messages if m["role"] == "tool"}


def test_one_failing_tool_does_not_lose_independent_successes(run_graph):
    def answer(messages):
        results = _tool_results(messages)
        assert results["ok"]["ok"] is True and results["bad"]["error"]["type"] == "timeout"
        return respond_text("Fund A NAV retrieved; fund B could not be retrieved (timeout).")(messages)

    result = run_graph(FakeLLM([respond_tools(
        tool_call("get_mutual_fund_nav", {"scheme_code": 102000}, "ok"),
        tool_call("get_mutual_fund_nav", {"scheme_code": 111111}, "bad"),
    ), answer]))
    assert result.status == "completed"
    assert [t.status for t in result.trace.tool_calls] == ["ok", "error"]
    assert result.trace.tool_calls[1].error_category == "timeout"


def test_repeated_failed_call_is_blocked_in_the_graph(run_graph):
    same = {"scheme_code": 99999999}
    llm = FakeLLM([respond_tools(tool_call("get_mutual_fund_nav", same, f"c{i}")) for i in range(3)]
                  + [respond_text("No data exists for scheme code 99999999.")])
    result = run_graph(llm)
    types = [t.result["error"]["type"] for t in result.trace.tool_calls]
    assert types == ["not_found", "repeated_call_blocked", "repeated_call_blocked"]
    assert result.http_calls == 1  # the blocked calls never reached MFapi.in
    assert result.status == "completed"


@pytest.mark.parametrize("error_type", ["model_unavailable", "model_timeout"])
def test_model_endpoint_failure_is_reported_and_traced(run_graph, settings, error_type):
    def fail(messages):
        raise LLMServiceError("Could not connect to the LLM gateway. Is subAPI running?", error_type=error_type,
                              detail="ConnectError: [Errno 61] 127.0.0.1:8787", latency_ms=12.0)

    result = run_graph(FakeLLM([fail]))
    assert result.status == "model_error"
    assert "Errno" not in result.final_answer and "127.0.0.1" not in result.final_answer
    assert "No financial data" in result.final_answer
    assert result.trace.failure == {"category": "model", "type": error_type,
                                    "message": "Could not connect to the LLM gateway. Is subAPI running?"}
    events = [e for e in result.trace.events if e["event"] == "model_call_failed"]
    assert events and events[0]["error_type"] == error_type and events[0]["latency_ms"] == 12.0
    saved = json.loads((settings.trace_dir / f"{result.trace.run_id}.json").read_text())
    assert saved["status"] == "model_error" and saved["failure"]["type"] == error_type


def test_unexpected_exception_ends_run_gracefully_and_saves_trace(run_graph, settings):
    def boom(messages):
        raise ValueError("unexpected SDK shape at /internal/path")

    result = run_graph(FakeLLM([boom]))
    assert result.status == "internal_error"
    assert "/internal/path" not in result.final_answer and "Traceback" not in result.final_answer
    assert result.trace.failure["category"] == "internal"
    assert (settings.trace_dir / f"{result.trace.run_id}.json").exists()


def test_trace_records_validation_start_end_retry_and_final_status(run_graph):
    responses = iter([fake_http_response(status_code=503), search_ok()])
    llm = FakeLLM([respond_tools(tool_call("search_mutual_funds", {"query": "HDFC"}, "a"),
                                 tool_call("search_mutual_funds", {"query": ""}, "b")),
                   respond_text("Found HDFC Large Cap Fund - Growth (102000).")])
    result = run_graph(llm, http=lambda *a, **k: next(responses))
    events = result.trace.events
    kinds = [e["event"] for e in events]
    assert kinds.count("tool_start") == 2 and kinds.count("tool_end") == 2
    validation = {e["tool_call_id"]: e["result"] for e in events if e["event"] == "tool_validation"}
    assert validation == {"a": "passed", "b": "failed"}
    retry = [e for e in events if e["event"] == "provider_attempt_failed"]
    assert retry and retry[0]["attempt"] == 1 and retry[0]["outcome"] == "http_503" and retry[0]["decision"] == "retry"
    ends = {e["tool_call_id"]: e for e in events if e["event"] == "tool_end"}
    assert ends["a"]["status"] == "ok" and ends["a"]["attempts"] == 2 and "duration_ms" in ends["a"]
    assert ends["b"]["error_category"] == "validation"
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "completed"
    assert result.trace.tool_calls[0].attempts[0]["outcome"] == "http_503"
    assert all(e["at_ms"] >= 0 for e in events)


def test_timeout_event_recorded(run_graph):
    llm = FakeLLM([respond_tools(tool_call("get_mutual_fund_nav", {"scheme_code": 111111}, "t")),
                   respond_text("MFapi.in timed out; no NAV is available.")])
    result = run_graph(llm)
    timeouts = [e for e in result.trace.events if e["event"] == "provider_attempt_failed" and e["outcome"] == "timeout"]
    assert len(timeouts) == 2  # first attempt + one retry
    assert timeouts[-1]["decision"] == "give_up_retries_exhausted"
    assert "attempts=timeout,timeout" in result.trace.render_text()


def test_trace_never_contains_alpha_vantage_key(settings):
    s = dataclasses.replace(settings, alpha_vantage_api_key=SECRET, alpha_vantage_base_url="https://av.test")
    llm = FakeLLM([respond_tools(tool_call("get_stock_history", {"symbol": "RELIANCE.BSE", "period": "1m"}, "s")),
                   respond_text("Alpha Vantage timed out.")])
    with patch(AV_HTTP, side_effect=requests.Timeout(f"https://av.test/query?apikey={SECRET}")):
        result = run_graph_agent("q", settings=s, llm=llm, registry=build_research_registry(s))
    saved = (s.trace_dir / f"{result.trace.run_id}.json").read_text()
    assert SECRET not in saved and SECRET not in result.trace.render_text()
