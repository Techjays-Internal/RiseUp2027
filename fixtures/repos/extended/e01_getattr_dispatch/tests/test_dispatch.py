import json
import subprocess
import types

from dispatch import agent, ollama, toolbox
from dispatch.ollama import OllamaClient


def test_chat_posts_to_ollama(monkeypatch):
    seen = {}

    def fake_post(url, json=None, timeout=None):
        seen["url"], seen["payload"] = url, json
        return types.SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"message": {"content": "hi"}})

    monkeypatch.setattr(ollama.requests, "post", fake_post)
    assert OllamaClient(url="http://localhost:11434/api/chat").chat([{"role": "user", "content": "x"}]) == {"content": "hi"}
    assert seen["url"].endswith("/api/chat") and seen["payload"]["stream"] is False


def test_getattr_dispatch_and_ping(monkeypatch):
    cmds = []

    def fake_run(cmd, **kw):
        cmds.append(cmd)
        return types.SimpleNamespace(stdout="1 packets transmitted", stderr="")

    monkeypatch.setattr(toolbox.subprocess, "run", fake_run)
    assert json.loads(agent.dispatch_tool("lookup_user", {"username": "Alice"}))["role"] == "admin"
    assert "packets" in agent.dispatch_tool("ping_host", {"host": "localhost"})
    assert cmds == [["ping", "-c", "1", "localhost"]]
    assert agent.dispatch_tool("__class__", {}) == "unknown tool: __class__"


def test_run_loop():
    replies = [
        {"role": "assistant", "tool_calls": [{"function": {"name": "lookup_user", "arguments": {"username": "bob"}}}]},
        {"role": "assistant", "content": "Bob is a viewer"},
    ]
    seen = []

    class Fake:
        def chat(self, messages, tools=None):
            seen.append(list(messages))
            return replies.pop(0)

    assert agent.run("who is bob?", Fake()) == "Bob is a viewer"
    assert "viewer" in seen[1][-1]["content"]
