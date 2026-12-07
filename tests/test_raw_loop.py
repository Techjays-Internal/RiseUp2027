"""The hand-written raw loop with a fake OpenAI client."""

import json
from types import SimpleNamespace

from support_agent.agents import raw_loop

from .conftest import EMILY


class FakeToolCall:
    def __init__(self, name, args, n=1):
        self.id = f"call_{n}"
        self.function = SimpleNamespace(name=name, arguments=json.dumps(args))

    def model_dump(self):
        return {"id": self.id, "type": "function",
                "function": {"name": self.function.name, "arguments": self.function.arguments}}


def _resp(content=None, calls=None):
    msg = SimpleNamespace(content=content, tool_calls=calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                           usage=SimpleNamespace(prompt_tokens=50, completion_tokens=10))


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.requests.append(kw)
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


def _install(monkeypatch, responses):
    client = FakeClient(responses)
    monkeypatch.setattr(raw_loop, "openai_client", lambda settings: client)
    return client


def test_raw_loop_calls_tools_and_answers(settings, tracer, monkeypatch):
    client = _install(monkeypatch, [
        _resp(calls=[FakeToolCall("verify_customer", EMILY, 1)]),
        _resp(calls=[FakeToolCall("get_order", {"order_id": "A1001"}, 2)]),
        _resp(content="Delivered on 2026-11-12."),
    ])
    reply = raw_loop.run_raw_loop(settings, "status of A1001?", tracer)
    assert reply == "Delivered on 2026-11-12."
    # hand-rolled state: assistant turn + one tool message per call
    last_messages = client.requests[-1]["messages"]
    assert [m["role"] for m in last_messages] == ["system", "user", "assistant", "tool", "assistant", "tool"]
    assert {t["function"]["name"] for t in client.requests[0]["tools"]} == {"verify_customer", "get_order"}
    assert tracer.events[-1]["event"] == "run_end" and tracer.events[-1]["status"] == "ok"


def test_raw_loop_refuses_tools_it_does_not_have(settings, tracer, monkeypatch):
    _install(monkeypatch, [
        _resp(calls=[FakeToolCall("resolve_case", {"order_id": "A1001", "reason": "defective", "action": "exchange"})]),
        _resp(content="I can't do that here."),
    ])
    raw_loop.run_raw_loop(settings, "exchange it", tracer)
    tool = [e for e in tracer.events if e["event"] == "tool_call"][0]
    assert tool["ok"] is False and "Unknown tool" in tool["result"]["error"]


def test_raw_loop_stops_at_max_steps(settings, tracer, monkeypatch):
    _install(monkeypatch, [_resp(calls=[FakeToolCall("get_order", {"order_id": "A1001"})])])
    reply = raw_loop.run_raw_loop(settings, "loop", tracer)
    assert "couldn't finish" in reply
    assert tracer.events[-1]["status"] == "max_steps"
    assert sum(e["event"] == "model_call" for e in tracer.events) == settings.max_steps


def test_raw_loop_reports_provider_failure(settings, tracer, monkeypatch):
    def boom(**kw):
        raise RuntimeError("down")
    client = _install(monkeypatch, [_resp(content="never")])
    client.chat.completions.create = boom
    reply = raw_loop.run_raw_loop(settings, "hi", tracer)
    assert reply.startswith("[assistant unavailable]") and tracer.events[-1]["status"] == "llm_error"
