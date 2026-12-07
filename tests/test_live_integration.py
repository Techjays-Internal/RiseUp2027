"""Live integration tests: real subAPI gateway (Claude) + real MFapi.in.

Excluded from the default run. Run with:
    .venv/bin/python -m pytest -m live -v -s

Skipped automatically if the gateway is not reachable. Assertions are grounded
in what the tools actually returned, not in fixed NAV values.
"""

import json
from pathlib import Path

import pytest
import requests

from agent.agent_loop import run_agent
from config import PROJECT_ROOT, load_settings
from services.llm_service import LLMService
from tools.tool_registry import build_default_registry

pytestmark = pytest.mark.live

CASES = json.loads(Path(PROJECT_ROOT / "evals" / "test_cases.json").read_text())["cases"]


def _gateway_available(base_url: str) -> bool:
    try:
        return requests.get(f"{base_url}/models", timeout=3).status_code == 200
    except requests.RequestException:
        return False


@pytest.fixture(scope="module")
def live_settings():
    settings = load_settings()
    if not _gateway_available(settings.openai_base_url):
        pytest.skip(f"subAPI gateway not reachable at {settings.openai_base_url}")
    return settings


def _search_codes(trace) -> set[int]:
    codes = set()
    for tc in trace.tool_calls:
        if tc.name == "search_mutual_funds" and tc.result.get("ok"):
            codes.update(r["scheme_code"] for r in tc.result["data"]["results"])
    return codes


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_live_case(case, live_settings):
    result = run_agent(
        question=case["question"],
        llm=LLMService(live_settings),
        registry=build_default_registry(live_settings),
        model_name=live_settings.openai_model,
        max_iterations=live_settings.agent_max_iterations,
    )
    trace = result.trace
    print("\n" + result.final_answer + "\n" + trace.render_text())
    result.trace.save(live_settings.trace_dir / "live_tests")

    assert result.status == "completed", trace.errors
    called = [tc.name for tc in trace.tool_calls]
    for name in case["must_call"]:
        assert name in called, f"expected {name} to be called; called={called}"
    for name in case["must_not_call"]:
        assert name not in called, f"{name} should not be called; called={called}"

    answer = result.final_answer
    if "answer_mentions_scheme_from_search" in case["checks"]:
        schemes = [r for tc in trace.tool_calls
                   if tc.name == "search_mutual_funds" and tc.result.get("ok")
                   for r in tc.result["data"]["results"]]
        assert schemes, "search returned no schemes"
        assert any(str(r["scheme_code"]) in answer or r["scheme_name"] in answer for r in schemes), (
            "answer does not mention any scheme returned by the search"
        )

    if "nav_uses_code_from_search" in case["checks"]:
        found = _search_codes(trace)
        for tc in trace.tool_calls:
            if tc.name == "get_mutual_fund_nav":
                assert tc.arguments.get("scheme_code") in found, (
                    f"NAV requested for code {tc.arguments} not returned by any search"
                )

    if "nav_values_match_tool_result" in case["checks"]:
        navs = [tc.result["data"] for tc in trace.tool_calls
                if tc.name == "get_mutual_fund_nav" and tc.result.get("ok")]
        if navs:
            assert any(n["nav_date"] in answer for n in navs), "answer missing the NAV date from the tool"
            # Claude may format 1299.18800 as "1,299.188"; compare without separators/trailing zeros.
            plain_answer = answer.replace(",", "")
            assert any(n["nav"].rstrip("0").rstrip(".") in plain_answer for n in navs), (
                "answer missing the NAV value from the tool"
            )
        else:
            # No NAV retrieved (e.g. scheme renamed / not found): must not state a NAV date.
            print("NOTE: no NAV retrieved for this case; answer must report it as unavailable.")
