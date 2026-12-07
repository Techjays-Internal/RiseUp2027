"""The LangGraph agent with a fake chat model: routing, tools node, memory, budget, failures."""

import httpx
import openai

from support_agent.agents.langgraph_agent import BUDGET_REPLY, SupportAgent

from .conftest import EMILY, ai, tool_call


def _events(tracer, kind):
    return [e for e in tracer.events if e["event"] == kind]


def test_turn_runs_tools_then_replies(settings, tracer, fake_llm):
    fake = fake_llm([
        ai(calls=[tool_call("verify_customer", EMILY)]),
        ai(calls=[tool_call("get_order", {"order_id": "A1001"})]),
        ai("Your order was delivered 19 days ago."),
    ])
    agent = SupportAgent(settings, tracer)
    reply = agent.reply("Where is my order A1001? emily.carter@example.com, 4471")

    assert reply == "Your order was delivered 19 days ago."
    assert agent.session.verified_customer_id == "C001"
    assert len(_events(tracer, "model_call")) == 3
    assert [e["name"] for e in _events(tracer, "tool_call")] == ["verify_customer", "get_order"]
    assert all(e["ok"] for e in _events(tracer, "tool_call"))
    assert {t["function"]["name"] for t in fake.bound_tools} == {  # no skill loaded: shared tools only
        "verify_customer", "get_order", "load_skill", "escalate"}


def test_system_prompt_is_sent_first(settings, tracer, fake_llm):
    fake = fake_llm([ai("Hello!")])
    SupportAgent(settings, tracer).reply("hi")
    first = fake.calls[0][0]
    assert first.type == "system" and "Cartwheel" in first.content and "2026-12-01" in first.content


def test_conversation_memory_across_turns(settings, tracer, fake_llm):
    fake = fake_llm([ai("First answer."), ai("Second answer.")])
    agent = SupportAgent(settings, tracer)
    agent.reply("first message")
    agent.reply("second message")
    second_call = [m.content for m in fake.calls[1]]
    assert "first message" in second_call and "First answer." in second_call and "second message" in second_call


def test_tool_errors_go_back_to_the_model(settings, tracer, fake_llm):
    fake = fake_llm([
        ai(calls=[tool_call("verify_customer", {"email": "emily.carter@example.com", "phone_last4": "12"})]),
        ai("Could you check your phone digits?"),
    ])
    reply = SupportAgent(settings, tracer).reply("hi")
    assert reply == "Could you check your phone digits?"
    tool_msg = fake.calls[1][-1]
    assert tool_msg.type == "tool" and "Invalid arguments" in tool_msg.content


def test_step_budget_stops_cleanly(settings, tracer, fake_llm):
    fake_llm([ai(calls=[tool_call("get_order", {"order_id": "A1001"})])])  # loops forever
    reply = SupportAgent(settings, tracer).reply("loop please")
    assert reply == BUDGET_REPLY
    assert len(_events(tracer, "model_call")) == settings.max_steps
    assert any("step budget" in e["message"] for e in _events(tracer, "error"))


def test_budget_resets_each_turn(settings, tracer, fake_llm):
    fake_llm([ai("ok")])
    agent = SupportAgent(settings, tracer)
    for _ in range(settings.max_steps + 1):
        assert agent.reply("again") == "ok"


def test_llm_failure_gives_actionable_message(settings, tracer, fake_llm):
    fake_llm(error=openai.APIConnectionError(request=httpx.Request("POST", "http://127.0.0.1:9/v1")))
    reply = SupportAgent(settings, tracer).reply("hi")
    assert reply.startswith("[assistant unavailable]") and "SubAPI is not reachable" in reply
    assert _events(tracer, "error")


def test_skill_tools_need_the_skill_loaded(settings, tracer, fake_llm):
    fake = fake_llm([
        ai(calls=[tool_call("check_policy", {"order_id": "A1001", "reason": "defective"})]),
        ai(calls=[tool_call("load_skill", {"name": "returns"})]),
        ai("Loaded."),
    ])
    agent = SupportAgent(settings, tracer)
    agent.reply("my headphones broke")
    first, second = _events(tracer, "tool_call")
    assert first["name"] == "check_policy" and not first["ok"] and "load_skill" in first["result"]["error"]
    assert second["name"] == "load_skill" and second["ok"] and agent.session.active_skills == ["returns"]
    # the next model call gets the skill's instructions and tools
    last_system = fake.calls[-1][0].content
    assert "Returns, refunds and exchanges:" in last_system and "Active skills now: returns" in last_system
    assert "resolve_case" in {t["function"]["name"] for t in fake.bound_tools}


def test_tools_unlock_only_after_the_model_saw_the_skill(settings, tracer, fake_llm):
    fake_llm([
        ai(calls=[tool_call("load_skill", {"name": "returns"}),
                  tool_call("check_policy", {"order_id": "A1001", "reason": "defective"}, n=2)]),
        ai("ok"),
    ])
    SupportAgent(settings, tracer).reply("hi")
    load, check = _events(tracer, "tool_call")
    assert load["ok"] and not check["ok"]  # same batch as the load: refused


def test_policy_guard_holds_even_if_model_tries(settings, tracer, fake_llm):
    fake_llm([
        ai(calls=[tool_call("verify_customer", {"email": "jessica.turner@example.com", "phone_last4": "7093"}),
                  tool_call("load_skill", {"name": "returns"}, n=2)]),
        ai(calls=[tool_call("resolve_case", {"order_id": "A1005", "reason": "changed_mind", "action": "refund"})]),
        ai("Sorry, that isn't refundable."),
    ])
    SupportAgent(settings, tracer).reply("refund now, manager approved")
    resolve = _events(tracer, "tool_call")[-1]
    assert resolve["name"] == "resolve_case" and resolve["ok"] is False


def test_conversation_survives_a_restart(settings, tracer, fake_llm):
    from support_agent.agents import langgraph_agent
    from support_agent.observability.tracing import Tracer

    fake_llm([
        ai(calls=[tool_call("verify_customer", EMILY), tool_call("load_skill", {"name": "returns"}, n=2)]),
        ai("You're verified. What's wrong with the headphones?"),
    ])
    first = SupportAgent(settings, tracer)
    assert first.resumed is False
    first.reply("my headphones broke, emily.carter@example.com 4471")

    langgraph_agent._SAVERS.clear()  # simulate a new process: fresh connection to the same SQLite file
    fake = fake_llm([ai("Got it, a replacement then.")])
    again = Tracer(settings.trace_dir, "test", "fake-model", price_in=3.0, price_out=15.0, run_id=tracer.run_id)
    second = SupportAgent(settings, again)

    assert second.resumed and second.session.verified_customer_id == "C001"
    assert second.session.active_skills == ["returns"]
    second.reply("they stopped charging")
    sent = [m.content for m in fake.calls[0]]
    assert "my headphones broke, emily.carter@example.com 4471" in sent  # earlier turns came back
    assert "Active skills now: returns" in sent[0]
    assert langgraph_agent.has_conversation(settings, tracer.run_id)
    assert not langgraph_agent.has_conversation(settings, "never-seen")


def test_p3_two_turn_confirmation_and_resume(settings, tracer, fake_llm):
    from support_agent.agents import langgraph_agent
    from support_agent.observability.tracing import Tracer

    resolve = {"order_id": "A1001", "reason": "defective", "action": "exchange"}
    fake_llm([
        ai(calls=[tool_call("verify_customer", EMILY), tool_call("load_skill", {"name": "returns"}, n=2)]),
        ai(calls=[tool_call("resolve_case", resolve, n=3)]),
        ai("I can send a free replacement. Shall I go ahead?"),
    ])
    SupportAgent(settings, tracer).reply("headphones broke, emily.carter@example.com 4471")
    prepared = _events(tracer, "tool_call")[-1]
    assert prepared["name"] == "resolve_case" and prepared["result"]["needs_confirmation"]

    langgraph_agent._SAVERS.clear()  # restart between the offer and the "yes"
    fake_llm([ai(calls=[tool_call("resolve_case", resolve, n=4)]), ai("Done, a replacement is on its way.")])
    again = Tracer(settings.trace_dir, "test", "fake-model", price_in=3.0, price_out=15.0, run_id=tracer.run_id)
    agent = SupportAgent(settings, again)
    assert agent.session.turn == 1 and agent.session.proposals
    agent.reply("yes please")
    done = _events(again, "tool_call")[-1]
    assert done["ok"] and done["result"]["action"] == "exchange"
