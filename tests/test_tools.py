"""Unit tests for the read-only tools and their safety guards. No model calls."""

from cia.tools import call_tool


def test_list_projects_finds_all_synthetic_projects():
    res = call_tool("list_projects", {})
    names = {p["name"] for p in res["data"]}
    assert res["ok"]
    assert {"ecommerce-app", "food-app", "booking-app", "subscription-app",
            "chatbot-app", "analytics-app"} <= names


def test_search_is_case_insensitive_and_returns_line_numbers():
    res = call_tool("search_code", {"project": "ecommerce-app", "text": "V1/CHARGES"})
    hits = res["data"]["hits"]
    assert res["ok"] and hits
    assert hits[0]["file"] == "app/payments/checkout.py"
    assert isinstance(hits[0]["line"], int)


def test_read_file_returns_numbered_lines():
    res = call_tool("read_file", {"project": "ecommerce-app", "path": "app/config.py"})
    assert res["ok"]
    assert '   8 |     DESCRIPTION_MODEL_VERSION = "3"' in res["data"]["content"]


def test_dependencies_python_and_node():
    py = call_tool("read_dependencies", {"project": "chatbot-app"})["data"]
    node = call_tool("read_dependencies", {"project": "food-app"})["data"]
    assert py["nimbus-ai"] == "1.8.0"
    assert node["@paysure/node"] == "3.1.0"


def test_read_config_includes_env_example():
    res = call_tool("read_config", {"project": "subscription-app"})
    assert ".env.example" in res["data"]


def test_guard_blocks_path_escape():
    res = call_tool("read_file", {"project": "ecommerce-app", "path": "../../../.env"})
    assert not res["ok"] and "inside the project" in res["error"]


def test_guard_blocks_unknown_project_and_traversal():
    res = call_tool("search_code", {"project": "../cia", "text": "x"})
    assert not res["ok"] and "unknown project" in res["error"]


def test_guard_blocks_real_env_files(tmp_path, monkeypatch):
    from cia import config
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / ".env").write_text("SECRET=abc")
    monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path)
    res = call_tool("read_file", {"project": "p", "path": ".env"})
    assert not res["ok"]
    assert call_tool("search_code", {"project": "p", "text": "SECRET"})["data"]["hits"] == []


def test_invalid_arguments_return_readable_error():
    res = call_tool("search_code", {"project": "food-app"})
    assert not res["ok"] and "text" in res["error"]


def test_unknown_tool_is_rejected():
    res = call_tool("delete_everything", {})
    assert not res["ok"] and "unknown tool" in res["error"]


def test_empty_search_text_is_rejected():
    res = call_tool("search_code", {"project": "food-app", "text": "   "})
    assert not res["ok"]
