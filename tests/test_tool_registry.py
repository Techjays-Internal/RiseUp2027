"""Unit tests for the tool registry (validation + dispatch)."""

import json

from tools.definitions import GET_MUTUAL_FUND_NAV, SEARCH_MUTUAL_FUNDS
from tools.tool_registry import ToolRegistry, build_default_registry


def make_registry(calls: list):
    registry = ToolRegistry()

    def search(query):
        calls.append(("search", query))
        return {"ok": True, "data": {"query": query, "results": []}}

    def nav(scheme_code):
        calls.append(("nav", scheme_code))
        return {"ok": True, "data": {"scheme_code": scheme_code}}

    registry.register(SEARCH_MUTUAL_FUNDS, search)
    registry.register(GET_MUTUAL_FUND_NAV, nav)
    return registry


def test_definitions_are_openai_compatible():
    registry = make_registry([])
    definitions = registry.get_definitions()
    assert [d["function"]["name"] for d in definitions] == ["search_mutual_funds", "get_mutual_fund_nav"]
    for d in definitions:
        assert d["type"] == "function"
        assert d["function"]["description"]
        assert d["function"]["parameters"]["type"] == "object"


def test_default_registry_has_both_tools(settings):
    registry = build_default_registry(settings)
    assert registry.has("search_mutual_funds")
    assert registry.has("get_mutual_fund_nav")
    assert not registry.has("delete_everything")


def test_execute_valid_call():
    calls = []
    outcome = make_registry(calls).execute("search_mutual_funds", json.dumps({"query": "HDFC"}))
    assert outcome.result["ok"] is True
    assert outcome.arguments == {"query": "HDFC"}
    assert outcome.latency_ms >= 0
    assert calls == [("search", "HDFC")]


def test_unknown_tool_is_rejected_without_execution():
    calls = []
    outcome = make_registry(calls).execute("delete_portfolio", "{}")
    assert outcome.result["ok"] is False
    assert outcome.result["error"]["type"] == "unknown_tool"
    assert "search_mutual_funds" in outcome.result["error"]["message"]
    assert calls == []


def test_invalid_json_arguments():
    calls = []
    outcome = make_registry(calls).execute("search_mutual_funds", "{not json")
    assert outcome.result["error"]["type"] == "invalid_arguments"
    assert calls == []


def test_arguments_must_be_object():
    outcome = make_registry([]).execute("search_mutual_funds", json.dumps(["HDFC"]))
    assert outcome.result["error"]["type"] == "invalid_arguments"


def test_missing_required_argument():
    outcome = make_registry([]).execute("search_mutual_funds", "{}")
    assert outcome.result["error"]["type"] == "invalid_arguments"
    assert "query" in outcome.result["error"]["message"]


def test_unexpected_argument_rejected():
    outcome = make_registry([]).execute("search_mutual_funds", json.dumps({"query": "HDFC", "limit": 5}))
    assert outcome.result["error"]["type"] == "invalid_arguments"
    assert "limit" in outcome.result["error"]["message"]


def test_blank_string_rejected():
    outcome = make_registry([]).execute("search_mutual_funds", json.dumps({"query": "   "}))
    assert outcome.result["error"]["type"] == "invalid_arguments"


def test_string_is_trimmed():
    calls = []
    make_registry(calls).execute("search_mutual_funds", json.dumps({"query": "  HDFC  "}))
    assert calls == [("search", "HDFC")]


def test_wrong_type_rejected():
    outcome = make_registry([]).execute("get_mutual_fund_nav", json.dumps({"scheme_code": "abc"}))
    assert outcome.result["error"]["type"] == "invalid_arguments"


def test_boolean_is_not_an_integer():
    outcome = make_registry([]).execute("get_mutual_fund_nav", json.dumps({"scheme_code": True}))
    assert outcome.result["error"]["type"] == "invalid_arguments"


def test_digit_string_coerced_to_integer():
    calls = []
    outcome = make_registry(calls).execute("get_mutual_fund_nav", json.dumps({"scheme_code": "102000"}))
    assert outcome.result["ok"] is True
    assert calls == [("nav", 102000)]


def test_non_positive_integer_rejected():
    outcome = make_registry([]).execute("get_mutual_fund_nav", json.dumps({"scheme_code": -5}))
    assert outcome.result["error"]["type"] == "invalid_arguments"


def test_empty_arguments_string_treated_as_empty_object():
    outcome = make_registry([]).execute("search_mutual_funds", "")
    assert outcome.result["error"]["type"] == "invalid_arguments"
    assert "query" in outcome.result["error"]["message"]


def test_tool_exception_is_wrapped():
    registry = ToolRegistry()

    def boom(query):
        raise RuntimeError("kaboom")

    registry.register(SEARCH_MUTUAL_FUNDS, boom)
    outcome = registry.execute("search_mutual_funds", json.dumps({"query": "x"}))
    assert outcome.result["ok"] is False
    assert outcome.result["error"]["type"] == "tool_exception"
    assert "kaboom" in outcome.result["error"]["message"]
