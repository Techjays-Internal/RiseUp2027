"""SubApiModel against a fake gateway: no network, no allowance used."""

import datetime as dt
import json
from pathlib import Path

import httpx
import pytest

from agent import raw_loop
from agent.llm import ModelError, SubApiModel, to_chat_messages
from agent.store import FileStore
from agent.tools import ToolContext, run_tool

ANSWER = (Path(__file__).resolve().parents[1] / "docs" / "demo-answer.json").read_text(
    encoding="utf-8"
)


def _reply(message: dict, finish: str) -> dict:
    """A chat-completions response body holding one choice."""
    return {
        "model": "claude-opus-5-5",
        "choices": [{"message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": 900, "completion_tokens": 40},
    }


def _call(cid: str, name: str, args: dict) -> dict:
    """One chat-completions tool call with JSON-encoded arguments."""
    return {
        "id": cid,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args)},
    }


class FakeGateway:
    """Plays the three turns a real model would: forecast, then evidence, then the answer."""

    def __init__(self):
        self.bodies: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.bodies.append(body)
        turn = len(self.bodies)
        if turn == 1:
            msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    _call("call_1", "get_forecast", {"location": "Chennai", "date": "2026-11-20"})
                ],
            }
            return httpx.Response(200, json=_reply(msg, "tool_calls"))
        if turn == 2:
            msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    _call("call_2a", "get_past_errors", {"lead_days": 2, "window_days": 30}),
                    _call("call_2b", "find_similar_days", {"date": "2026-11-20", "k": 10}),
                ],
            }
            return httpx.Response(200, json=_reply(msg, "tool_calls"))
        return httpx.Response(200, json=_reply({"role": "assistant", "content": ANSWER}, "stop"))


def test_subapi_full_run_through_fake_gateway():
    gateway = FakeGateway()
    model = SubApiModel(model="claude-opus-5-5", transport=httpx.MockTransport(gateway))
    result = raw_loop.run(
        "What will the weather be in Chennai on 2026-11-20?",
        dt.date(2026, 11, 18),
        model,
        runs_dir=None,
    )

    assert result.answer["status"] == "ok"
    assert result.answer["raw"]["tmax_c"] == 31.7  # from the tool, not the model
    assert result.totals["cost_usd"] == 0.0  # subscription, not billed per token

    first, second, third = gateway.bodies
    assert first["reasoning_effort"] and first["tool_choice"] == "auto"
    assert all("strict" not in t["function"] for t in first["tools"])  # the gateway rejects strict
    assert first["messages"][0]["role"] == "system"
    tool_msgs = [m for m in third["messages"] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["call_1", "call_2a", "call_2b"]
    assert second["messages"][-2]["tool_calls"][0]["function"]["name"] == "get_forecast"


def test_subapi_usage_limit_becomes_model_error():
    def limited(request):
        """Fake gateway that always answers with a usage-limit error."""
        return httpx.Response(
            429,
            headers={"Retry-After": "600"},
            json={"error": {"code": "provider_rate_limit", "message": "paused"}},
        )

    model = SubApiModel(transport=httpx.MockTransport(limited))
    with pytest.raises(ModelError, match="429 provider_rate_limit.*retry after 600s"):
        model.respond("Today is 2026-11-18", [{"role": "user", "content": "hi"}], [])


def test_assistant_and_tool_blocks_translate():
    msgs = [
        {"role": "user", "content": "q"},
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "checking"},
                {
                    "type": "tool_use",
                    "id": "c1",
                    "name": "get_forecast",
                    "input": {"location": "Chennai", "date": "2026-11-20"},
                },
            ],
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "c1",
                    "content": '{"error": "x"}',
                    "is_error": True,
                }
            ],
        },
    ]
    out = to_chat_messages("sys", msgs)
    assert [m["role"] for m in out] == ["system", "user", "assistant", "tool"]
    assert (
        out[2]["content"] == "checking"
        and json.loads(out[2]["tool_calls"][0]["function"]["arguments"])["location"] == "Chennai"
    )


@pytest.mark.parametrize(
    "args",
    [
        {"lead_days": "2", "window_days": 30},  # wrong type
        {"lead_days": True, "window_days": 30},  # bool is not an integer
        {"lead_days": 2},  # missing
        {"lead_days": 2, "window_days": 30, "extra": 1},  # unexpected
        ["not", "an", "object"],
    ],
)
def test_run_tool_rejects_bad_arguments(args):
    ctx = ToolContext(FileStore(), dt.date(2026, 11, 18), allow_live_fetch=False)
    result, is_error, _ = run_tool(ctx, "get_past_errors", args)
    assert is_error and "arguments" in result["error"]
