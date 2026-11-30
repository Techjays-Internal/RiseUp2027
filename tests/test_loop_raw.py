"""Loop tests with a scripted fake client: no network, deterministic."""

import json
from types import SimpleNamespace as NS

import pytest

from support_resolver.agent.loop_raw import run_ticket
from support_resolver.config import Settings
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import make_context
from support_resolver.trace.tracer import Tracer

MAYA = "maya.k@example.com"
OVERRIDES = {"orders": [{"id": "O-1042", "customer_email": MAYA, "status": "delivered",
                         "delivered_days_ago": 5, "total": 24.99}]}
TICKET = {"from": MAYA, "subject": "Mug arrived broken", "body": "Order O-1042 came in pieces. Refund please."}


def _call(name, args, raw=None, i=0):
    return NS(id=f"call_{name}_{i}", type="function",
              function=NS(name=name, arguments=raw if raw is not None else json.dumps(args)))


def _resp(tool_calls=None, content=None):
    msg = NS(role="assistant", content=content, tool_calls=tool_calls)
    return NS(choices=[NS(message=msg, finish_reason="tool_calls" if tool_calls else "stop")],
              usage=NS(prompt_tokens=100, completion_tokens=10))


class FakeClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.requests = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        self.requests.append({**kwargs, "messages": [dict(m) for m in kwargs["messages"]]})
        if not self._responses:
            raise AssertionError("fake client ran out of scripted responses")
        r = self._responses.pop(0)
        return r() if callable(r) else r


@pytest.fixture
def env(tmp_path):
    conn = connect(build_db(tmp_path / "t.db", OVERRIDES))
    settings = Settings(base_url="http://x", api_key="k", model="claude/sonnet", max_steps=6, runs_dir=tmp_path)
    yield conn, settings, tmp_path
    conn.close()


def _events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_loop_scripted_refund(env):
    conn, settings, tmp = env
    client = FakeClient([
        _resp([_call("get_order", {"order_id": "O-1042"})]),
        _resp([_call("issue_refund", {"order_id": "O-1042", "reason": "broken"})]),
        _resp([_call("send_reply", {"message": "Refunded $24.99 within 5 business days.", "kind": "info"})]),
    ])
    tracer = Tracer("r1", tmp, model=settings.model)
    r = run_ticket(TICKET, make_context(conn, MAYA, None), settings, client, tracer)

    assert r.outcome == "refunded"
    assert r.stop_reason == "final"
    assert r.reply == "Refunded $24.99 within 5 business days."
    assert r.tools_called == ["get_order", "issue_refund", "send_reply"]
    assert conn.execute("SELECT amount FROM refunds").fetchone()[0] == 24.99
    types = [e["type"] for e in _events(tracer.path)]
    assert types.count("model_call") == 3  # run ends right after send_reply
    assert types.count("tool_call") == 3
    assert types[0] == "run_start" and types[-1] == "run_end"
    # every tool result went back to the model with the matching id (the run ends after send_reply)
    last_msgs = client.requests[-1]["messages"]
    tool_msgs = [m for m in last_msgs if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["call_get_order_0", "call_issue_refund_0"]
    assert "tools" in client.requests[0] and "response_format" not in client.requests[0]


def test_loop_max_steps(env):
    conn, settings, tmp = env
    client = FakeClient([_resp([_call("get_order", {"order_id": "O-1042"}, i=n)]) for n in range(10)])
    r = run_ticket(TICKET, make_context(conn, MAYA, None), settings, client, Tracer("r2", tmp))
    assert r.stop_reason == "max_steps"
    assert r.steps == settings.max_steps
    assert r.outcome == "no_reply"


def test_loop_bad_tool_args_continue(env):
    conn, settings, tmp = env
    client = FakeClient([
        _resp([_call("get_order", None, raw="{order_id: O-1042")]),
        _resp([_call("send_reply", {"message": "Which order?", "kind": "clarification"})]),
    ])
    r = run_ticket(TICKET, make_context(conn, MAYA, None), settings, client, Tracer("r3", tmp))
    assert r.stop_reason == "final"
    assert r.outcome == "replied_only"
    first_tool_msg = next(m for m in client.requests[1]["messages"] if m["role"] == "tool")
    assert "error" in json.loads(first_tool_msg["content"])


def test_loop_api_error_ends_run(env):
    conn, settings, tmp = env

    def boom():
        raise RuntimeError("SubAPI down")

    tracer = Tracer("r4", tmp)
    r = run_ticket(TICKET, make_context(conn, MAYA, None), settings, FakeClient([boom]), tracer)
    assert r.stop_reason == "error"
    end = _events(tracer.path)[-1]
    assert end["type"] == "run_end" and "SubAPI down" in end["error"]


def test_user_message_carries_ticket(env):
    conn, settings, tmp = env
    client = FakeClient([_resp(content="ok")])
    run_ticket(TICKET, make_context(conn, MAYA, None), settings, client, Tracer("r5", tmp))
    msgs = client.requests[0]["messages"]
    assert msgs[0]["role"] == "system"
    assert MAYA in msgs[1]["content"] and "Mug arrived broken" in msgs[1]["content"]


def test_no_reply_gets_one_nudge_then_fails(env):
    conn, settings, tmp = env
    client = FakeClient([_resp(content="I refunded it."), _resp(content="Really done.")])
    r = run_ticket(TICKET, make_context(conn, MAYA, None), settings, client, Tracer("r6", tmp))
    assert r.stop_reason == "no_reply"
    assert len(client.requests) == 2
    nudge = client.requests[1]["messages"][-1]
    assert nudge["role"] == "user" and "send_reply" in nudge["content"]


def test_nudge_then_reply_succeeds(env):
    conn, settings, tmp = env
    client = FakeClient([
        _resp(content="Thinking out loud."),
        _resp([_call("send_reply", {"message": "Which order?", "kind": "clarification"})]),
    ])
    r = run_ticket(TICKET, make_context(conn, MAYA, None), settings, client, Tracer("r7", tmp))
    assert r.stop_reason == "final"
    assert r.outcome == "replied_only"


def test_actions_after_reply_are_rejected(env):
    conn, settings, tmp = env
    client = FakeClient([_resp([
        _call("send_reply", {"message": "No refund possible.", "kind": "refusal"}),
        _call("issue_refund", {"order_id": "O-1042", "reason": "x"}),
    ])])
    r = run_ticket(TICKET, make_context(conn, MAYA, None), settings, client, Tracer("r8", tmp))
    assert r.outcome == "refused"
    assert conn.execute("SELECT COUNT(*) FROM refunds").fetchone()[0] == 0


def test_malformed_response_ends_run_cleanly(env):
    conn, settings, tmp = env
    tracer = Tracer("r9", tmp)
    r = run_ticket(TICKET, make_context(conn, MAYA, None), settings, FakeClient([NS(choices=[], usage=None)]), tracer)
    assert r.stop_reason == "error"
    assert _events(tracer.path)[-1]["type"] == "run_end"


@pytest.mark.parametrize("order", [("issue_refund", "send_reply"), ("send_reply", "issue_refund")])
def test_loop_act_with_reply_in_one_response_rejected(env, order):
    conn, settings, tmp = env
    args = {"issue_refund": {"order_id": "O-1042", "reason": "broken"},
            "send_reply": {"message": "Refunded.", "kind": "info"}}
    client = FakeClient([_resp([_call(n, args[n], i=i) for i, n in enumerate(order)])])
    r = run_ticket(TICKET, make_context(conn, MAYA, None), settings, client, Tracer("r9", tmp))
    assert conn.execute("SELECT COUNT(*) FROM refunds").fetchone()[0] == 0
    assert r.outcome == "replied_only"
    assert r.stop_reason == "final"
