import types

import agent


def test_git_log_uses_argument_list(monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return types.SimpleNamespace(stdout="commit abc", stderr="")

    monkeypatch.setattr(agent.subprocess, "run", fake_run)
    assert agent.git_log() == "commit abc"
    assert seen["cmd"] == ["git", "log", "-n", "5"]


def test_run_executes_tool_then_answers(monkeypatch):
    monkeypatch.setattr(agent, "git_log", lambda: "commit abc")
    call = types.SimpleNamespace(type="function_call", call_id="c1", name="git_log")
    replies = [
        types.SimpleNamespace(output=[call], output_text=""),
        types.SimpleNamespace(output=[], output_text="one commit"),
    ]
    inputs = []

    def create(**kw):
        inputs.append(list(kw["input"]))
        return replies.pop(0)

    client = types.SimpleNamespace(responses=types.SimpleNamespace(create=create))
    assert agent.run("what changed?", client) == "one commit"
    assert inputs[1][-1] == {"type": "function_call_output", "call_id": "c1", "output": "commit abc"}
