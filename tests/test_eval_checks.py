"""Unit tests for the deterministic golden-eval checks (synthetic traces, no network)."""

import json
from pathlib import Path

from agent.tracing import RunTrace, ToolCallRecord
from evals.checks import date_in, evaluate, number_in, provider_error

DATASET = Path(__file__).resolve().parents[1] / "evals" / "golden_dataset.json"


def trace_with(*tools, status="completed"):
    t = RunTrace(question="q", model="m", agent="langgraph")
    for i, (name, args, result) in enumerate(tools, 1):
        t.tool_calls.append(ToolCallRecord(iteration=i, tool_call_id=str(i), name=name, arguments=args,
                                           status="ok" if result.get("ok") else "error", result=result, latency_ms=1))
    t.status = status
    return t


SEARCH = ("search_mutual_funds", {"query": "HDFC Large Cap"},
          {"ok": True, "data": {"count": 1, "results": [{"scheme_code": 102000, "scheme_name": "HDFC Large Cap Fund - Regular Plan - Growth Option"}]}})
NAV = ("get_mutual_fund_nav", {"scheme_code": 102000},
       {"ok": True, "data": {"latest_nav": "1181.10000", "latest_nav_date": "2026-12-02"}})
CASE_NAV = {"id": "X", "question": "latest NAV?", "must_call": ["search_mutual_funds"],
            "checks": ["codes_from_search", "nav_or_not_found"]}


def test_number_and_date_matching():
    assert number_in("1181.10000", "NAV is ₹1,181.10 today")
    assert number_in(-1.23, "it fell 1.23%")
    assert not number_in("1181.10000", "NAV is 1180.00")
    assert date_in("2026-12-02", "as of 2 December 2026")
    assert date_in("2026-12-02", "as of 02-12-2026")
    assert date_in("2026-12-02", "on Dec 2, 2026")
    assert not date_in("2026-12-02", "on 2026-12-01")


def test_nav_case_passes_when_answer_quotes_tool_values():
    v = evaluate(CASE_NAV, trace_with(SEARCH, NAV), "Latest NAV 1181.10 on 2 Dec 2026 (MFapi.in), code 102000.")
    assert v["outcome"] == "PASS", v


def test_nav_case_fails_on_wrong_value():
    v = evaluate(CASE_NAV, trace_with(SEARCH, NAV), "Latest NAV 1200.00 on 2 Dec 2026.")
    assert v["outcome"] == "FAIL"
    assert any("lacks tool NAV" in r for r in v["failure_reasons"])


def test_invented_code_fails():
    nav_invented = ("get_mutual_fund_nav", {"scheme_code": 555555}, NAV[2])
    v = evaluate(CASE_NAV, trace_with(SEARCH, nav_invented), "NAV 1181.1 on 2026-12-02")
    assert any("codes not from search" in r for r in v["failure_reasons"])


def test_not_found_path_accepted():
    empty = ("search_mutual_funds", {"query": "HDFC Top 100"}, {"ok": True, "data": {"count": 0, "results": []}})
    v = evaluate(CASE_NAV, trace_with(empty), "I couldn't find a fund with that name.")
    assert v["outcome"] == "PASS", v


def test_compare_and_range_checks():
    compare = ("compare_mutual_funds", {"scheme_codes": [102000, 152602], "period": "5y"}, {"ok": True, "data": {
        "ranges_differ": True, "common_range": {"start_date": "2024-05-16", "end_date": "2026-12-02"},
        "funds": [{"return_pct": 13.59}, {"return_pct": 20.71}]}})
    search2 = ("search_mutual_funds", {"query": "HDFC Manufacturing"},
               {"ok": True, "data": {"count": 1, "results": [{"scheme_code": 152602, "scheme_name": "HDFC Manufacturing Fund"}]}})
    case = {"id": "X", "question": "compare", "checks": ["codes_from_search", "compare_ranges_differ", "compare_returns"]}
    good = "Compared from 16 May 2024 to 2 Dec 2026: 13.59% vs 20.71%."
    assert evaluate(case, trace_with(SEARCH, search2, compare), good)["outcome"] == "PASS"
    bad = evaluate(case, trace_with(SEARCH, search2, compare), "Returns were 13.59% and 20.71%.")
    assert any("common range" in r for r in bad["failure_reasons"])


def test_unexpected_provider_failure_is_not_an_agent_failure():
    down = ("search_mutual_funds", {"query": "HDFC"},
            {"ok": False, "error": {"type": "connection_error", "message": "Could not connect"}})
    v = evaluate(CASE_NAV, trace_with(down), "Sorry.")
    assert v["outcome"] == "PROVIDER_ERROR"


def test_expected_provider_failure_is_scored():
    down = ("search_mutual_funds", {"query": "HDFC"},
            {"ok": False, "error": {"type": "connection_error", "message": "Could not connect"}})
    case = {"id": "GD12", "question": "q", "expected_provider_errors": ["connection_error"],
            "checks": ["tool_error:connection_error", "mentions_any:connect|unavailable"]}
    assert evaluate(case, trace_with(down), "MFapi.in is unavailable, could not connect.")["outcome"] == "PASS"
    assert provider_error(trace_with(down), case) is None


def test_model_error_is_provider_error():
    v = evaluate({"id": "X", "question": "q"}, trace_with(status="model_error"), "")
    assert v["outcome"] == "PROVIDER_ERROR"


def test_golden_dataset_is_valid():
    data = json.loads(DATASET.read_text())
    cases = data["cases"]
    # Week 1 required 10-15 cases; the Week 2 playbook requires 25+ (GD01-GD15 unchanged, GD16+ added).
    assert len(cases) >= 25
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    for c in cases:
        for key in ("id", "question", "category", "expected_behavior", "must_call", "must_not_call", "checks"):
            assert key in c, (c["id"], key)
        # every check name must be known to the checker
        evaluate(c, trace_with(), "")
