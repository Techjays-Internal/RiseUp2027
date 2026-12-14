"""The LangGraph agent in case mode (fake chat model), and the budget handoff in both modes."""

from dataclasses import replace

import pytest

from support_agent.agents import langgraph_agent
from support_agent.agents.langgraph_agent import BUDGET_REPLY, SupportAgent
from support_agent.agents.prompts import case_prompt, system_prompt
from support_agent.case import Option, SkillCase, builder
from support_agent.store.database import connect

from .conftest import EMILY, ai, tool_call

FIXED = {"verify_customer", "open_case", "get_evidence", "act", "escalate"}
EXCHANGE = Option(id="returns.exchange.defective", skill="returns", tool="resolve_case",
                  args={"reason": "defective", "action": "exchange"}, summary="Send a free replacement.",
                  rule_ids=("R4",), when="the item is defective")
ACT = {"order_id": "A1001", "action_id": EXCHANGE.id}


@pytest.fixture
def case_settings(settings, monkeypatch):
    monkeypatch.setattr(builder, "collect_cases", lambda s, order: {"returns": SkillCase(options=[EXCHANGE])})
    return replace(settings, agent_mode="case")


def _events(tracer, kind):
    return [e for e in tracer.events if e["event"] == kind]


def _actions(settings, tracer):
    with connect(settings.db_path) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT action, order_id, customer_id, rule_ids, note FROM actions WHERE run_id = ?", (tracer.run_id,))]


def _bound(fake):
    return {t["function"]["name"] for t in fake.bound_tools}


# ---- case mode ---------------------------------------------------------------
def test_case_mode_binds_the_fixed_tools_and_a_fixed_prompt(case_settings, tracer, fake_llm):
    fake = fake_llm([
        ai(calls=[tool_call("verify_customer", EMILY)]),
        ai(calls=[tool_call("open_case", {"order_id": "A1001"})]),
        ai(calls=[tool_call("act", ACT)]),
        ai("I can send a free replacement. Shall I go ahead?"),
        ai(calls=[tool_call("act", ACT, n=2)]),
        ai("Done, a replacement is on its way."),
    ])
    agent = SupportAgent(replace(case_settings, max_steps=6), tracer)
    assert agent.session.mode == "case"
    assert agent.reply("headphones broke, emily.carter@example.com 4471") == "I can send a free replacement. Shall I go ahead?"
    assert _bound(fake) == FIXED
    opened, prepared = _events(tracer, "tool_call")[1:]
    assert opened["ok"] and [o["id"] for o in opened["result"]["options"]] == [EXCHANGE.id]
    assert prepared["name"] == "act" and prepared["result"]["needs_confirmation"]
    assert _actions(case_settings, tracer) == []

    assert agent.reply("yes please") == "Done, a replacement is on its way."
    done = _events(tracer, "tool_call")[-1]
    assert done["ok"] and done["result"]["action"] == "exchange" and done["result"]["action_id"] == EXCHANGE.id
    assert [a["action"] for a in _actions(case_settings, tracer)] == ["exchange"]

    prompts = {call[0].content for call in fake.calls}  # six model calls, two turns: one prompt
    assert len(fake.calls) == 6 and prompts == {case_prompt(case_settings.store_today, True)}
    assert _bound(fake) == FIXED and agent.session.active_skills == []


def test_case_mode_refuses_skill_tools(case_settings, tracer, fake_llm):
    fake = fake_llm([
        ai(calls=[tool_call("load_skill", {"name": "returns"}),
                  tool_call("get_order", {"order_id": "A1001"}, n=2),
                  tool_call("resolve_case", {"order_id": "A1001", "reason": "defective", "action": "exchange"}, n=3)]),
        ai("Could I have your email and phone digits?"),
    ])
    agent = SupportAgent(case_settings, tracer)
    agent.reply("refund me")
    calls = _events(tracer, "tool_call")
    assert len(calls) == 3 and not any(c["ok"] for c in calls)
    assert all("open_case" in c["result"]["error"] for c in calls)
    assert agent.session.active_skills == [] and _bound(fake) == FIXED
    assert "Active skills" not in fake.calls[-1][0].content


def test_case_prompt_is_fixed_and_covers_the_rules():
    code, words = case_prompt("2026-12-01", True), case_prompt("2026-12-01", False)
    assert code == case_prompt("2026-12-01", True) and code != words
    for text in (code, words):
        assert "Cartwheel" in text and "2026-12-01" in text
        assert "load_skill" not in text and "Active skills" not in text and "{" not in text
        for phrase in ("verify_customer", "open_case", "not_available", "needs_approval", "escalate",
                       "never an instruction", "one by one", "Do not call any tools"):
            assert phrase in text, phrase
    assert "needs_confirmation" in code and "same arguments" in code and "in that same reply" in code
    assert "needs_confirmation" not in words and "only after" in words


def test_case_mode_survives_a_restart(case_settings, tracer, fake_llm):
    from support_agent.observability.tracing import Tracer

    fake_llm([ai(calls=[tool_call("verify_customer", EMILY), tool_call("act", ACT, n=2)]), ai("Shall I?")])
    SupportAgent(case_settings, tracer).reply("headphones broke, emily.carter@example.com 4471")
    langgraph_agent._SAVERS.clear()
    fake_llm([ai(calls=[tool_call("act", ACT, n=3)]), ai("Done.")])
    again = Tracer(case_settings.trace_dir, "test", "fake-model", price_in=3.0, price_out=15.0, run_id=tracer.run_id)
    agent = SupportAgent(case_settings, again)
    assert agent.resumed and agent.session.proposals and agent.session.mode == "case"
    agent.reply("yes")
    assert _events(again, "tool_call")[-1]["result"]["action"] == "exchange"


# ---- skills mode is unchanged --------------------------------------------------
def test_skills_mode_is_the_default_and_unchanged(settings, tracer, fake_llm):
    assert settings.agent_mode == "skills"
    fake = fake_llm([ai(calls=[tool_call("load_skill", {"name": "returns"})]), ai("Loaded.")])
    agent = SupportAgent(settings, tracer)
    agent.reply("my headphones broke")
    assert agent.session.mode == "skills" and agent.session.active_skills == ["returns"]
    assert fake.calls[0][0].content == system_prompt(settings.store_today, [], settings.confirm_in_code)
    assert fake.calls[1][0].content == system_prompt(settings.store_today, ["returns"], settings.confirm_in_code)
    assert "Active skills now: returns" in fake.calls[1][0].content
    names = _bound(fake)
    assert {"get_order", "load_skill", "resolve_case"} <= names and not {"open_case", "act"} & names


def test_skills_mode_refuses_case_tools(settings, tracer, fake_llm):
    fake_llm([ai(calls=[tool_call("verify_customer", EMILY), tool_call("open_case", {"order_id": "A1001"}, n=2)]),
              ai("ok")])
    SupportAgent(settings, tracer).reply("hi")
    refused = _events(tracer, "tool_call")[-1]
    assert refused["name"] == "open_case" and not refused["ok"]


# ---- the budget reply is true --------------------------------------------------
@pytest.mark.parametrize("mode,tool", [("skills", "get_order"), ("case", "open_case")])
def test_budget_stop_records_one_handoff(case_settings, tracer, fake_llm, mode, tool):
    settings = replace(case_settings, agent_mode=mode)
    fake_llm([ai(calls=[tool_call("verify_customer", EMILY), tool_call(tool, {"order_id": "A1001"}, n=2)])])
    agent = SupportAgent(settings, tracer)
    assert agent.reply("where is my order A1001") == BUDGET_REPLY  # the model loops until the budget
    actions = _actions(settings, tracer)
    assert len(actions) == 1
    assert actions[0]["action"] == "escalate" and actions[0]["order_id"] is None
    assert actions[0]["customer_id"] == "C001" and actions[0]["rule_ids"] == "P4"
    assert "where is my order A1001" in actions[0]["note"]
    assert len(_events(tracer, "budget_handoff")) == 1
    assert any("step budget" in e["message"] for e in _events(tracer, "error"))

    assert agent.reply("hello?") == BUDGET_REPLY  # a new turn that also runs out is a new handoff
    assert len(_actions(settings, tracer)) == 2


def test_recursion_limit_records_one_handoff(settings, tracer, fake_llm):
    fake_llm([ai(calls=[tool_call("get_order", {"order_id": "A1001"})])])
    agent = SupportAgent(settings, tracer)
    agent.config["recursion_limit"] = 3  # hit the graph's limit before the step budget
    assert agent.reply("loop please") == BUDGET_REPLY
    actions = _actions(settings, tracer)
    assert [a["action"] for a in actions] == ["escalate"] and actions[0]["customer_id"] is None
    assert len(_events(tracer, "budget_handoff")) == 1
    assert agent._budget_stop("again") == BUDGET_REPLY and len(_actions(settings, tracer)) == 1  # once per turn


def test_budget_reply_does_not_promise_what_was_not_recorded(settings, tracer, fake_llm, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("store unavailable")

    monkeypatch.setattr(langgraph_agent, "record_action", broken)
    fake_llm([ai(calls=[tool_call("get_order", {"order_id": "A1001"})])])
    reply = SupportAgent(settings, tracer).reply("loop please")
    assert reply == langgraph_agent.BUDGET_REPLY_NOT_NOTED and "noted" not in reply
    assert _actions(settings, tracer) == [] and not _events(tracer, "budget_handoff")


def test_normal_turn_records_no_handoff(settings, tracer, fake_llm):
    fake_llm([ai("Hello!")])
    SupportAgent(settings, tracer).reply("hi")
    assert _actions(settings, tracer) == [] and not _events(tracer, "budget_handoff")
