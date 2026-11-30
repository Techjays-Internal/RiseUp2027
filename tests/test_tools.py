"""Tool schemas and the dispatcher: errors go back to the model, never up to the loop."""

import json

from autobi.tools import ANSWER_TOOLS, ONBOARD_TOOLS, execute


def test_every_tool_is_strict_with_closed_schema():
    for tool in ONBOARD_TOOLS:
        assert tool["strict"] is True and tool["input_schema"]["additionalProperties"] is False


def test_only_onboarding_can_save_the_profile():
    assert "save_profile" in {t["name"] for t in ONBOARD_TOOLS}
    assert "save_profile" not in {t["name"] for t in ANSWER_TOOLS}


def test_run_query_returns_rows_as_json(workspace):
    text, is_error, _ = execute(workspace, "run_query",
                                {"source": "billing", "query": "SELECT COUNT(*) FROM plans", "save_as": None})
    assert not is_error and json.loads(text)["rows"] == [[3]]


def test_tool_error_comes_back_as_an_error_result(workspace):
    text, is_error, _ = execute(workspace, "run_query",
                                {"source": "billing", "query": "DROP TABLE plans", "save_as": None})
    assert is_error and "SELECT" in text


def test_unknown_tool_is_an_error_result(workspace):
    text, is_error, _ = execute(workspace, "drop_everything", {})
    assert is_error and "Unknown tool" in text


def test_save_profile_writes_the_file(workspace):
    text, is_error, _ = execute(workspace, "save_profile", {"markdown": "# Profile\nBilling and CRM."})
    assert not is_error and workspace.profile_path.read_text().startswith("# Profile")
