import types

from fixbot import tools
from fixbot.agent import FixAgent


def test_file_tools(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "PROJECT", tmp_path)
    assert tools.apply_patch("pkg/a.py", "x = 1\n") == "wrote pkg/a.py"
    assert tools.read_source("pkg/a.py") == "x = 1\n"


def test_run_tests_uses_subprocess(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "PROJECT", tmp_path)
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return types.SimpleNamespace(returncode=0, stdout="1 passed")

    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    assert tools.run_tests("tests") == "exit=0\n1 passed"
    assert seen["cmd"][-1] == "tests"


def test_agent_loop(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "PROJECT", tmp_path)
    use = types.SimpleNamespace(type="tool_use", id="1", name="apply_patch", input={"path": "m.py", "new_content": "ok"})
    replies = [types.SimpleNamespace(content=[use]), types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text="fixed")])]
    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=lambda **kw: replies.pop(0)))
    assert FixAgent(client).run("fix m.py") == "fixed"
    assert (tmp_path / "m.py").read_text() == "ok"
