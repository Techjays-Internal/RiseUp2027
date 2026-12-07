"""Chat turns on the LangGraph agent: shared thread history, chat prompt, pause and resume."""

import json

import pytest
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver

from support_resolver.agent.agent_langgraph import resume_langgraph, run_chat_turn
from support_resolver.agent.prompt import CHAT_SYSTEM_PROMPT, SYSTEM_PROMPT, chat_message
from support_resolver.config import Settings
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import make_context
from support_resolver.trace.tracer import Tracer
from fakes_lc import ScriptedChatModel

MAYA = "maya.k@example.com"
OVERRIDES = {"orders": [
    {"id": "O-1042", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 24.99},
    {"id": "O-1060", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 89.0},
]}
REPLY = ("send_reply", {"message": "Refunded $24.99", "kind": "info"})
ASK = ("send_reply", {"message": "Which order?", "kind": "clarification"})
THREAD = "chat-1"


@pytest.fixture
def env(tmp_path):
    conn = connect(build_db(tmp_path / "t.db", OVERRIDES))
    settings = Settings(base_url="http://x", api_key="k", model="claude/sonnet", max_steps=6, runs_dir=tmp_path)
    yield conn, settings, tmp_path, InMemorySaver()
    conn.close()


def _turn(env, text, responses, first_turn, run_id="t"):
    conn, settings, tmp, saver = env
    tracer = Tracer(run_id, tmp, model=settings.model)
    model = ScriptedChatModel(responses)
    r = run_chat_turn(text, MAYA, make_context(conn, MAYA, None), settings, tracer, checkpointer=saver,
                      thread_id=THREAD, first_turn=first_turn, model=model)
    return r, model, tracer


def test_two_turns_share_history(env):
    r1, _, _ = _turn(env, "I want a refund", [[ASK]], True, "t1")
    assert (r1.outcome, r1.stop_reason) == ("replied_only", "final")
    r2, model2, _ = _turn(env, "The mug, O-1042", [[("get_order", {"order_id": "O-1042"})],
                                                   [("issue_refund", {"order_id": "O-1042", "reason": "broken"})],
                                                   [REPLY]], False, "t2")
    assert (r2.outcome, r2.stop_reason) == ("refunded", "final")
    first_input = str(model2.inputs[0])
    assert "Which order?" in first_input
    assert "I want a refund" in first_input and "The mug, O-1042" in first_input


def test_chat_prompt_used(env):
    _, model, _ = _turn(env, "hi", [[ASK]], True)
    system = next(m for m in model.inputs[0] if isinstance(m, SystemMessage))
    assert system.content == CHAT_SYSTEM_PROMPT
    assert CHAT_SYSTEM_PROMPT.startswith(SYSTEM_PROMPT) and CHAT_SYSTEM_PROMPT != SYSTEM_PROMPT


def test_first_turn_names_customer(env):
    _, model1, _ = _turn(env, "hi", [[ASK]], True, "t1")
    human1 = [m for m in model1.inputs[0] if isinstance(m, HumanMessage)]
    assert human1[0].content.startswith("Signed-in customer: maya.k@example.com")
    _, model2, _ = _turn(env, "the mug", [[ASK]], False, "t2")
    human2 = [m for m in model2.inputs[0] if isinstance(m, HumanMessage)]
    assert human2[-1].content == "the mug"
    assert chat_message("x", MAYA, False) == "x"
    assert chat_message("x", MAYA, True) == f"Signed-in customer: {MAYA}\n\nx"
    assert chat_message("x", MAYA, True, None) == f"Signed-in customer: {MAYA}\n\nx"
    assert chat_message("x", MAYA, True, "- Customer: hi") == (
        f"Signed-in customer: {MAYA}\n\n<earlier_chat>\n- Customer: hi\n</earlier_chat>\n\nCustomer's message:\nx")
    assert chat_message("x", MAYA, False, "- Customer: hi") == "x"  # only the first turn carries it
    assert "<earlier_chat>" in CHAT_SYSTEM_PROMPT


def test_chat_turn_pauses_and_resumes_with_chat_prompt(env):
    conn, settings, tmp, saver = env
    first, _, _ = _turn(env, "refund O-1060", [[("issue_refund", {"order_id": "O-1060", "reason": "broken"})]],
                        True, "seg1")
    assert first.stop_reason == "paused" and len(first.pending) == 1
    model = ScriptedChatModel([[REPLY]])
    r = resume_langgraph(THREAD, first.pending, {first.pending[0].approval_id: ("approve", None)},
                         make_context(conn, MAYA, None), settings, Tracer("seg2", tmp, model=settings.model),
                         model=model, checkpointer=saver, resumed_from="seg1", system_prompt=CHAT_SYSTEM_PROMPT)
    assert r.outcome == "refunded"
    system = next(m for m in model.inputs[0] if isinstance(m, SystemMessage))
    assert system.content == CHAT_SYSTEM_PROMPT


def test_run_start_event(env):
    _, _, tracer = _turn(env, "hello there", [[ASK]], True)
    start = json.loads(tracer.path.read_text().splitlines()[0])
    assert start["type"] == "run_start"
    assert start["chat_turn"] == "hello there" and start["customer"] == MAYA and start["thread_id"] == THREAD
