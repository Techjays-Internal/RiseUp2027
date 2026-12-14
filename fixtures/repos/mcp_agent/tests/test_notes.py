import types
from pathlib import Path

from notes.client import chat, load_mcp_servers
from notes.server import add_note, search_notes


def test_notes_roundtrip():
    add_note("groceries", "milk and eggs")
    assert search_notes("milk") == ["groceries"]


def test_client():
    servers = load_mcp_servers(str(Path(__file__).parent.parent / ".mcp.json"))
    assert set(servers) == {"filesystem", "github"}
    reply = types.SimpleNamespace(content=[types.SimpleNamespace(text="hi")])
    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=lambda **kw: reply))
    assert chat(client, "hello") == "hi"
