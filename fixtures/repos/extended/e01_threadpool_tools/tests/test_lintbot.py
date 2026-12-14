import types

from lintbot import tools
from lintbot.agent import LintAgent


def _use(id_, name, **inp):
    return types.SimpleNamespace(type="tool_use", id=id_, name=name, input=inp)


def _resp(*blocks):
    return types.SimpleNamespace(content=list(blocks))


def _client(replies, seen):
    def create(**kw):
        seen.append(list(kw["messages"]))
        return replies.pop(0)

    return types.SimpleNamespace(messages=types.SimpleNamespace(create=create))


def test_parallel_tools(tmp_path, monkeypatch):
    src = tmp_path / "a.py"
    src.write_text("import os\n")
    fake = types.SimpleNamespace(stdout="F401 unused import", stderr="")
    monkeypatch.setattr(tools.subprocess, "run", lambda cmd, **kw: fake)
    replies = [
        _resp(_use("1", "run_lint", path=str(src)), _use("2", "read_source", path=str(src))),
        _resp(types.SimpleNamespace(type="text", text="done")),
    ]
    seen = []
    assert LintAgent(_client(replies, seen)).run("fix") == "done"
    results = seen[1][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["1", "2"]
    assert "F401" in results[0]["content"] and "import os" in results[1]["content"]


def test_write_fix(tmp_path):
    src = tmp_path / "b.py"
    tools.write_fix(str(src), "x = 1\n")
    assert tools.read_source(str(src)) == "x = 1\n"
