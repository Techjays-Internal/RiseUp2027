import json
import pathlib
import types

import client
import server


def test_list_tickets_filters_by_status():
    assert [t["id"] for t in server.list_tickets()] == [1, 3]
    assert [t["id"] for t in server.list_tickets("closed")] == [2]


def test_ask_uses_fake_client():
    seen = {}

    def create(**kw):
        seen.update(kw)
        return types.SimpleNamespace(content=[types.SimpleNamespace(text="two open")])

    fake = types.SimpleNamespace(messages=types.SimpleNamespace(create=create))
    assert client.ask("open tickets?", fake) == "two open"
    assert seen["messages"][0]["content"] == "open tickets?"


def test_mcp_config_declares_two_servers():
    cfg = json.loads((pathlib.Path(__file__).parent.parent / ".mcp.json").read_text())
    assert sorted(cfg["mcpServers"]) == ["filesystem", "tickets"]
