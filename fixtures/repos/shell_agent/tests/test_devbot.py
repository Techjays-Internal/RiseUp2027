import types

from devbot import tools
from devbot.agent import DevAgent


def test_tools(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "WORKSPACE", tmp_path)
    assert tools.write_file("a.txt", "hello") == "wrote 5 bytes"
    assert tools.read_file("a.txt") == "hello"
    assert "hello" in tools.run_command("cat a.txt")


def test_agent_loop(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "WORKSPACE", tmp_path)
    use = types.SimpleNamespace(type="tool_use", id="1", name="write_file", input={"path": "x.py", "content": "pass"})
    replies = [types.SimpleNamespace(content=[use]), types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text="done")])]
    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=lambda **kw: replies.pop(0)))
    assert DevAgent(client).run("make x.py") == "done"
    assert (tmp_path / "x.py").read_text() == "pass"
