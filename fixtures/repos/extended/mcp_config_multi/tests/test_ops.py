import types
from pathlib import Path

from opsmcp.client import chat, load_mcp_servers
from opsmcp.server import HOSTS, drain_host, list_hosts


def test_inventory_tools():
    assert list_hosts("web") == ["web-1", "web-2"]
    assert drain_host("web-2") == "web-2 draining"
    assert HOSTS["web-2"]["state"] == "draining"
    assert drain_host("nope").startswith("unknown")


def test_client_and_config():
    servers = load_mcp_servers(str(Path(__file__).parent.parent / ".mcp.json"))
    assert set(servers) == {"filesystem", "sentry", "inventory"}
    reply = types.SimpleNamespace(content=[types.SimpleNamespace(text="3 hosts")])
    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=lambda **kw: reply))
    assert chat(client, "how many hosts?") == "3 hosts"
