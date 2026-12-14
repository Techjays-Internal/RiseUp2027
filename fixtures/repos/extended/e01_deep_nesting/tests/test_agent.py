import json
import types

from corp.platform.ai.agents.core.llm import LLMClient
from corp.platform.ai.agents.runner import ReportAgent
from corp.platform.ai.agents.tools import fs


def _client(replies):
    def create(**kw):
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=replies.pop(0))])

    return types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))


def _msg(content=None, calls=None):
    return types.SimpleNamespace(content=content, tool_calls=calls)


def _call(id_, name, args):
    return types.SimpleNamespace(id=id_, function=types.SimpleNamespace(name=name, arguments=json.dumps(args)))


def test_tools_roundtrip(tmp_path):
    cfg = tmp_path / "a.toml"
    cfg.write_text("x=1")
    assert fs.read_config(str(cfg)) == "x=1"
    out = tmp_path / "r.txt"
    fs.write_report(str(out), "done")
    assert out.read_text() == "done"


def test_agent_reads_then_writes(tmp_path):
    cfg = tmp_path / "a.toml"
    cfg.write_text("x=1")
    out = tmp_path / "r.txt"
    replies = [
        _msg(calls=[_call("1", "read_config", {"path": str(cfg)})]),
        _msg(calls=[_call("2", "write_report", {"path": str(out), "body": "x is 1"})]),
        _msg(content="finished"),
    ]
    agent = ReportAgent(LLMClient(_client(replies)))
    assert agent.run("summarise") == "finished"
    assert out.read_text() == "x is 1"
