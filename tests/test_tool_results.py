"""Week 3 fix for the Week 2 evaluator's probe: a tool that returns the wrong type must not
crash the run. Its result is validated, turned into an error, and the project goes to a human."""

import itertools

import pytest

from cia import config, tools
from cia.graph import build_graph
from cia.tools import call_tool
from cia.tracing import Tracer
from tests.test_scenarios import GOOD_NOTICE, FakeLLM

VERDICT = {"status": "NOT_AFFECTED", "severity": "none", "reason": "not used", "evidence": []}


@pytest.fixture(autouse=True)
def _no_trace_files(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TRACES_DIR", tmp_path / "traces")


def _replace(monkeypatch, name, fn):
    _, schema, desc = tools.TOOLS[name]
    monkeypatch.setitem(tools.TOOLS, name, (fn, schema, desc))


BAD_RESULTS = [
    "just a string",                                    # not a result dict at all
    None,                                               # nothing
    {"ok": True, "data": "hits as a string", "error": None},  # right envelope, wrong data
    {"ok": True, "data": {"hits": "oops"}, "error": None},     # hits is not a list
    {"ok": True, "data": {"hits": [{"file": 1}]}, "error": None},  # hit missing fields
]


@pytest.mark.parametrize("bad", BAD_RESULTS)
def test_malformed_tool_result_becomes_an_error(monkeypatch, bad):
    _replace(monkeypatch, "search_code", lambda **kw: bad)
    res = call_tool("search_code", {"project": "food-app", "text": "x"})
    assert res["ok"] is False and "malformed result" in res["error"]


@pytest.mark.parametrize("bad", BAD_RESULTS)
def test_malformed_search_result_does_not_crash_the_run(monkeypatch, bad):
    _replace(monkeypatch, "search_code", lambda **kw: bad)
    final = build_graph(FakeLLM({"parse_notice": [GOOD_NOTICE], "judge": [VERDICT]}),
                        Tracer("test", "synthetic")).invoke({"notice_text": "notice"})
    statuses = {v.status for v in final["verdicts"]}
    assert statuses == {"NEEDS_REVIEW"}  # every scan was partial, so nobody gets an all-clear


def test_malformed_project_list_stops_cleanly(monkeypatch):
    _replace(monkeypatch, "list_projects", lambda **kw: {"ok": True, "data": "not a list", "error": None})
    final = build_graph(FakeLLM({"parse_notice": [GOOD_NOTICE], "judge": [VERDICT]}),
                        Tracer("test", "synthetic")).invoke({"notice_text": "notice"})
    assert final.get("error") and not final.get("verdicts")


def test_good_results_still_pass_validation():
    assert call_tool("list_projects", {})["ok"]
    assert call_tool("search_code", {"project": "food-app", "text": "axios"})["ok"]
    assert call_tool("read_file", {"project": "food-app", "path": "package.json"})["ok"]
    assert call_tool("read_dependencies", {"project": "food-app"})["ok"]
    assert call_tool("read_config", {"project": "subscription-app"})["ok"]


def test_tool_retries_back_off_exponentially():
    delays = tools.TOOL_RETRY_DELAYS_S
    assert len(delays) >= 3 and all(b > a for a, b in itertools.pairwise(delays)) and sum(delays) <= 10
