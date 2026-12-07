"""Routing tests for the LangGraph agent with a scripted fake model (no network, no LLM)."""
import json

import httpx
import openai
from langchain_core.messages import AIMessage, HumanMessage

from luna.agent import NUDGE, run_graph
from luna.tools import Session
from luna.trace import Tracer

FIX = [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -400}]  # verified on S01: duct drops under the beam


class Scripted:
    """Stands in for the chat model: returns (or raises) the next scripted reply and records what it was sent."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def invoke(self, messages):
        self.seen.append(list(messages))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def call(name, args, n=1):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{n}"}],
                     usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110})


def run(tmp_path, replies, max_steps=12):
    session = Session.for_scene("S01")
    tracer = Tracer("test-run", "S01", "graph", "Fix clash C1", "fake", echo=False, runs_dir=tmp_path)
    llm = Scripted(replies)
    result = run_graph(session, "Fix clash C1", tracer, max_steps, llm=llm)
    trace = [json.loads(line) for line in tracer.path.read_text().splitlines()]
    return result, session, llm, trace


def test_submits_a_verified_fix(tmp_path):
    replies = [
        call("inspect_clash", {"clash_id": "C1"}, 1),
        call("try_fix", {"clash_id": "C1", "edits": FIX}, 2),
        call("submit_options", {"clash_id": "C1", "verdict": "fixed", "message": "Drop the duct.",
                                "options": [{"title": "Drop D1 400 mm", "edits": FIX, "why": "Clears B1."}]}, 3),
    ]
    (reason, steps, error), session, llm, trace = run(tmp_path, replies)
    assert (reason, steps, error) == ("submitted", 3, None)
    assert session.submission["verdict"] == "fixed" and session.submission["options"][0]["verified"]
    models = [t for t in trace if t["type"] == "model_call"]
    tools_ = [t for t in trace if t["type"] == "tool_call"]
    assert [m["step"] for m in models] == [1, 2, 3] and models[0]["input_tokens"] == 100
    assert [t["name"] for t in tools_] == ["inspect_clash", "try_fix", "submit_options"]
    # The model sees the tool result as JSON in a ToolMessage.
    assert json.loads(llm.seen[1][-1].content)["clash"]["id"] == "C1"


def test_nudges_once_then_stops_without_submission(tmp_path):
    (reason, steps, error), session, llm, _ = run(tmp_path, [AIMessage("I think it is fine."), AIMessage("Done.")])
    assert (reason, steps, error) == ("no_submission", 2, None)
    assert isinstance(llm.seen[1][-1], HumanMessage) and llm.seen[1][-1].content == NUDGE
    assert session.submission is None


def test_nudge_can_lead_to_submission(tmp_path):
    replies = [AIMessage("Thinking."),
               call("submit_options", {"clash_id": "C1", "verdict": "no_verified_fix", "message": "Ask the engineer."})]
    (reason, steps, _), session, _, _ = run(tmp_path, replies)
    assert (reason, steps) == ("submitted", 2)
    assert session.submission["verdict"] == "no_verified_fix"


def test_stops_at_max_steps(tmp_path):
    # Distinct args each time: identical calls would be caught by the loop detector first (tests/test_harness.py).
    replies = [call("inspect_clash", {"clash_id": f"C{i}"}, i) for i in range(10)]
    (reason, steps, error), _, llm, _ = run(tmp_path, replies, max_steps=3)
    assert (reason, steps, error) == ("max_steps", 3, None)
    assert len(llm.seen) == 3


def test_malformed_tool_call_gets_an_error_back(tmp_path):
    bad = AIMessage(content="", invalid_tool_calls=[{"name": "try_fix", "args": "{not json", "id": "call_x",
                                                     "error": "bad json", "type": "invalid_tool_call"}])
    (reason, steps, _), _, llm, trace = run(tmp_path, [bad, AIMessage("hm"), AIMessage("hm")])
    assert (reason, steps) == ("no_submission", 3)
    assert "error" in json.loads(llm.seen[1][-1].content)
    assert [t["ok"] for t in trace if t["type"] == "tool_call"] == [False]


def _rate_limited():
    response = httpx.Response(429, headers={"retry-after": "0"}, request=httpx.Request("POST", "http://test"))
    return openai.RateLimitError("busy", response=response, body=None)


def test_retries_after_429(tmp_path):
    replies = [_rate_limited(),
               call("submit_options", {"clash_id": "C1", "verdict": "no_verified_fix", "message": "Blocked."})]
    (reason, steps, error), *_ = run(tmp_path, replies)
    assert (reason, steps, error) == ("submitted", 1, None)


def _bad_gateway():
    response = httpx.Response(502, request=httpx.Request("POST", "http://test"))
    return openai.InternalServerError("The CLI returned an invalid function-call response.", response=response, body=None)


def test_retries_after_gateway_502(tmp_path, monkeypatch):
    monkeypatch.setattr("luna.harness._sleep", lambda s: None)
    replies = [_bad_gateway(),
               call("submit_options", {"clash_id": "C1", "verdict": "no_verified_fix", "message": "Blocked."})]
    (reason, steps, error), *_ = run(tmp_path, replies)
    assert (reason, steps, error) == ("submitted", 1, None)


def test_gateway_502s_past_the_retry_limit_end_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr("luna.harness._sleep", lambda s: None)
    monkeypatch.setenv("LUNA_MODEL_RETRIES", "1")
    (reason, steps, error), *_ = run(tmp_path, [_bad_gateway(), _bad_gateway()])
    assert (reason, steps) == ("error", 0)  # failed on the first model call
    assert "InternalServerError" in error


def test_api_error_ends_the_run(tmp_path, monkeypatch):
    monkeypatch.setenv("LUNA_MODEL_RETRIES", "1")
    replies = [call("list_clashes", {}), _rate_limited(), _rate_limited()]
    (reason, steps, error), *_ = run(tmp_path, replies)
    assert (reason, steps) == ("error", 1)
    assert "RateLimitError" in error
