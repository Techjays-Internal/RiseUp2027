"""Week 2 Tuesday: tool hardening. Kill a tool, hang a tool, feed malformed data, return an
empty result, and check the agent never crashes and never turns a failure into an all-clear.
Fake model only: no tokens."""

import time

import pytest

from cia import config, tools
from cia.tools import call_tool
from tests.test_scenarios import GOOD_NOTICE, run_graph

NOT_AFFECTED_JUDGE = {"status": "NOT_AFFECTED", "severity": "none", "reason": "only a comment"}


@pytest.fixture(autouse=True)
def _fast(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TRACES_DIR", tmp_path / "traces")
    monkeypatch.setattr(tools, "TOOL_RETRY_DELAYS_S", (0, 0))


def _replace_tool(monkeypatch, name, fn):
    _, schema, desc = tools.TOOLS[name]
    monkeypatch.setitem(tools.TOOLS, name, (fn, schema, desc))


# ------------------------------------------------------------------ single tool calls
def test_killed_tool_returns_readable_error_not_a_crash(monkeypatch):
    def killed(**_):
        raise RuntimeError("process killed")
    _replace_tool(monkeypatch, "search_code", killed)
    res = call_tool("search_code", {"project": "ecommerce-app", "text": "x"})
    assert res == {"ok": False, "data": None, "error": "search_code failed: RuntimeError: process killed"}


def test_hung_tool_times_out(monkeypatch):
    monkeypatch.setattr(config, "TOOL_TIMEOUT_S", 0.2)
    _replace_tool(monkeypatch, "search_code", lambda **_: time.sleep(5))
    t0 = time.time()
    res = call_tool("search_code", {"project": "ecommerce-app", "text": "x"})
    assert time.time() - t0 < 2
    assert not res["ok"] and "timed out" in res["error"] and "narrower" in res["error"]


def test_transient_file_error_is_retried(monkeypatch):
    calls = []

    def flaky(**_):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("file is locked")
        return {"ok": True, "data": {"hits": [], "truncated": False}, "error": None}
    _replace_tool(monkeypatch, "search_code", flaky)
    assert call_tool("search_code", {"project": "ecommerce-app", "text": "x"})["ok"]
    assert len(calls) == 3


def test_file_error_that_never_clears_gives_up_with_reason(monkeypatch):
    def locked(**_):
        raise PermissionError("file is locked")
    _replace_tool(monkeypatch, "search_code", locked)
    res = call_tool("search_code", {"project": "ecommerce-app", "text": "x"})
    assert not res["ok"] and "after 3 attempts" in res["error"] and "locked" in res["error"]


def test_wrong_use_is_not_retried(monkeypatch):
    calls = []

    def wrong(**_):
        calls.append(1)
        raise tools.ToolError("unknown project 'nope'")
    _replace_tool(monkeypatch, "search_code", wrong)
    assert call_tool("search_code", {"project": "nope", "text": "x"})["error"] == "unknown project 'nope'"
    assert len(calls) == 1


def test_malformed_package_json_gives_actionable_error(monkeypatch, tmp_path):
    proj = tmp_path / "broken-app"
    proj.mkdir()
    (proj / "package.json").write_text('{"dependencies": {"paysure": "2.9.0",}', encoding="utf-8")
    monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path)
    res = call_tool("read_dependencies", {"project": "broken-app"})
    assert not res["ok"] and "not valid JSON" in res["error"] and "read_file" in res["error"]


def test_package_json_with_wrong_shape_does_not_crash(monkeypatch, tmp_path):
    proj = tmp_path / "odd-app"
    proj.mkdir()
    (proj / "package.json").write_text('{"dependencies": ["paysure"]}', encoding="utf-8")
    monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path)
    assert call_tool("read_dependencies", {"project": "odd-app"}) == {"ok": True, "data": {}, "error": None}


def test_empty_project_gives_empty_result_not_error(monkeypatch, tmp_path):
    (tmp_path / "empty-app").mkdir()
    monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path)
    res = call_tool("search_code", {"project": "empty-app", "text": "/v1/charges"})
    assert res == {"ok": True, "data": {"hits": [], "truncated": False}, "error": None}


# ------------------------------------------------------------------ whole agent
def test_failed_search_is_never_an_all_clear(monkeypatch):
    """The dangerous case: search fails -> zero hits -> 'NOT_AFFECTED'. Must be NEEDS_REVIEW."""
    real = tools.TOOLS["search_code"][0]

    def broken_for_ecommerce(project, text):
        if project == "ecommerce-app":
            raise RuntimeError("disk read failed")
        return real(project=project, text=text)
    _replace_tool(monkeypatch, "search_code", broken_for_ecommerce)
    final, verdicts, _ = run_graph({"parse_notice": [GOOD_NOTICE], "judge": [NOT_AFFECTED_JUDGE]})
    assert verdicts["ecommerce-app"].status == "NEEDS_REVIEW"
    assert "tool failed" in verdicts["ecommerce-app"].reason
    assert verdicts["chatbot-app"].status == "NOT_AFFECTED"  # healthy projects unchanged


def test_failed_dependency_read_blocks_all_clear_from_judge(monkeypatch):
    """Even when the model says NOT_AFFECTED, a partial scan is escalated."""
    def broken(project):
        raise tools.ToolError("package.json is not valid JSON")
    _replace_tool(monkeypatch, "read_dependencies", broken)
    final, verdicts, _ = run_graph({"parse_notice": [GOOD_NOTICE], "judge": [NOT_AFFECTED_JUDGE]})
    assert verdicts and all(v.status == "NEEDS_REVIEW" for v in verdicts.values())


def test_every_tool_killed_still_finishes_with_a_report(monkeypatch):
    def killed(**_):
        raise RuntimeError("killed")
    for name in ("search_code", "read_dependencies", "read_file"):
        _replace_tool(monkeypatch, name, killed)
    final, verdicts, _ = run_graph({"parse_notice": [GOOD_NOTICE], "judge": [NOT_AFFECTED_JUDGE]})
    assert verdicts and all(v.status == "NEEDS_REVIEW" for v in verdicts.values())
