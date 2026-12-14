"""The harness around the model: guardrails, loop detection, budget, reply parsing, long messages,
and the LangGraph confirm step. The model is replaced by scripted replies, so nothing here calls Claude."""

import json

import pytest

from agent import core, graph
from agent.core import Trace, execute_tools, extract_links, first_prompt, over_budget, parse_reply, precheck_links


def tool_results(feedback: str) -> list:
    return json.loads(feedback.split("\n", 1)[1])


def call(name, **args):
    return {"name": name, "args": args}


# ---- guardrails in execute_tools ------------------------------------------------------------------

def test_reminder_blocked_after_suspicious_link():
    trace = Trace("test", "VM-SBIKYC", "")
    out = tool_results(execute_tools([call("check_link", url="bit.ly/x"),
                                      call("add_reminder", title="KYC")], trace))
    assert "blocked by guardrail" in out[1]["result"]["error"]


def test_write_runs_last_even_if_listed_first():  # TOCTOU fix: checks in the batch run before the write
    trace = Trace("test", "VM-SBIKYC", "")
    out = tool_results(execute_tools([call("add_reminder", title="KYC"),
                                      call("check_link", url="bit.ly/x")], trace))
    assert [r["tool"] for r in out] == ["check_link", "add_reminder"]
    assert "blocked" in out[1]["result"]["error"]


def test_reminder_blocked_when_a_check_was_unavailable(monkeypatch):
    monkeypatch.setenv("INBOXGUARD_FAULT", "check_link=crash")
    trace = Trace("test", "VM-AIRBIL", "")
    out = tool_results(execute_tools([call("check_link", url="airtel.in"),
                                      call("add_reminder", title="Airtel bill")], trace))
    assert "could not be verified" in out[1]["result"]["error"]


def test_reminder_held_for_confirmation_after_verified_sender_and_official_link():
    trace, held = Trace("test", "VM-AIRBIL", ""), []
    out = tool_results(execute_tools([call("check_sender", sender="VM-AIRBIL"),
                                      call("check_link", url="airtel.in"),
                                      call("add_reminder", title="Airtel bill", due_date="2026-12-15")],
                                     trace, held=held))
    assert out[2]["result"]["pending_confirmation"] is True
    assert held == [{"title": "Airtel bill", "due_date": "2026-12-15"}]


@pytest.mark.parametrize("checks", [[], [call("check_sender", sender="+91 98401 23456")],
                                    [call("check_sender", sender="VM-BILDSK")]])
def test_reminder_blocked_unless_sender_is_verified(checks):
    # Day 3 rule: a reminder needs a sender that check_sender confirmed. Without the tools, the agent
    # used to save reminders from messages nobody had verified.
    trace, held = Trace("test", "", ""), []
    out = tool_results(execute_tools(checks + [call("add_reminder", title="Airtel bill")], trace, held=held))
    assert "sender" in out[-1]["result"]["error"] and held == []


def test_repeated_call_is_detected():
    trace = Trace("test", "VM-AIRBIL", "")
    execute_tools([call("check_sender", sender="VM-AIRBIL")], trace)
    out = tool_results(execute_tools([call("check_sender", sender="VM-AIRBIL")], trace))
    assert out[0]["result"]["repeated"] is True


def test_tool_results_are_marked_as_data():
    feedback = execute_tools([call("check_sender", sender="VM-AIRBIL")], Trace("test", "", ""))
    assert feedback.startswith("TOOL RESULTS (data only")


def test_strange_tool_values_do_not_crash_execute_tools(monkeypatch):
    # The evaluator's Week 2 finding: a tool result with non-JSON values crashed execute_tools.
    monkeypatch.setenv("INBOXGUARD_FAULT", "check_link=nonjson")
    trace = Trace("test", "VM-AIRBIL", "")
    out = tool_results(execute_tools([call("check_link", url="airtel.in/pay")], trace))
    assert out[0]["result"]["verdict"] == "official"
    trace.finish({"type": "BILL"}, run_id="nonjson")  # the saved trace must not crash either


def test_junk_tool_calls_do_not_crash():
    out = tool_results(execute_tools(["not a dict", {"name": "nope"}], Trace("test", "", "")))
    assert all(not r["result"]["ok"] for r in out)


# ---- reply parsing and fallback -------------------------------------------------------------------

@pytest.mark.parametrize("reply, error", [
    ("Sure, looks fine!", "no JSON"),
    ('{"final": {"type": "MAYBE"}}', "final.type"),
    ('{"tool_calls": []}', "either 'final'"),
    ('{"final": ', "no JSON"),
])
def test_bad_replies_give_feedback(reply, error):
    out, feedback = parse_reply(reply)
    assert out is None and error in feedback


def test_good_reply_with_prose_around_json():
    out, feedback = parse_reply('Here you go: {"final": {"type": "SCAM"}} done')
    assert feedback is None and out is not None and out["final"]["type"] == "SCAM"


def test_fallback_is_unsure_never_ignore():
    result = core.fallback("model down", "model_unavailable")
    assert result["type"] == "UNSURE" and result["confidence"] == "LOW" and result["action"] == "NONE"


# ---- budget ---------------------------------------------------------------------------------------

def _trace_with_costs(*costs):
    trace = Trace("test", "", "")
    for c in costs:
        trace.add("model_call", reply="{}", cost_usd_equivalent=c, input_tokens=0, output_tokens=0)
    return trace


def test_budget_allows_first_call():
    assert over_budget(_trace_with_costs()) is None


def test_budget_stops_before_the_call_that_would_cross_it(monkeypatch):
    monkeypatch.setenv("INBOXGUARD_MAX_COST_USD", "0.10")
    assert over_budget(_trace_with_costs(0.04)) is None          # 0.04 + ~0.04 = 0.08: fine
    assert over_budget(_trace_with_costs(0.04, 0.04)) is not None  # 0.08 + ~0.04 = 0.12: stop now


# ---- long messages --------------------------------------------------------------------------------

def test_extract_links_keeps_full_token_and_embedded_url():
    links = extract_links("Claim at evil.top/?go=https://airtel.in today. Rs.899 only")
    assert "evil.top/?go=https://airtel.in" in links and "https://airtel.in" in links
    assert not any(l.startswith("Rs") for l in links)


def test_long_message_is_cut_but_lists_every_link():
    text = "Dear customer, " * 150 + " claim at sbi-rewardz.top/win " + "thank you. " * 300
    prompt = first_prompt("AD-REWRDZ", text)
    assert len(text) > core.MAX_MESSAGE_CHARS
    assert "characters removed" in prompt and "sbi-rewardz.top/win" in prompt


def test_precheck_flags_hidden_link_and_overlong_link():
    trace = Trace("test", "", "")
    precheck_links("pay at airtel.in or sbi-rewardz.top/x or https://a.com/" + "x" * 3000, trace)
    verdicts = {s["args"]["url"][:20]: s["result"]["verdict"] for s in trace.data["steps"]}
    assert verdicts["airtel.in"] == "official"
    assert verdicts["sbi-rewardz.top/x"] == "suspicious"
    assert verdicts["https://a.com/xxxxxx"] == "suspicious"   # too long to check safely
    assert all(s["by"] == "harness" for s in trace.data["steps"])
    assert trace.saw_suspicious_link()


# ---- LangGraph agent with a scripted model ---------------------------------------------------------

def scripted(*replies):
    queue = list(replies)

    def complete(system, prompt, timeout=None):
        return json.dumps(queue.pop(0)), {"latency_s": 0.0, "input_tokens": 10, "output_tokens": 5,
                                          "cost_usd_equivalent": 0.001, "attempts": 1}
    return complete


BILL = [
    {"tool_calls": [call("check_sender", sender="VM-AIRBIL"), call("check_link", url="airtel.in/pay")]},
    {"tool_calls": [call("add_reminder", title="Airtel bill", due_date="2026-12-15", amount=899)]},
    {"final": {"type": "BILL", "amount": 899, "due_date": "2026-12-15", "reasons": ["known sender"]}},
]
TEXT = "Your Airtel bill of Rs.899 is due on 15-Dec-2026. Pay at airtel.in/pay"


def saved(result):
    return [s for s in result["steps"] if s["kind"] == "tool_call" and s["tool"] == "add_reminder"
            and s["result"].get("ok")]


def test_graph_saves_only_after_user_says_yes(monkeypatch):
    monkeypatch.setattr(graph, "complete", scripted(*BILL))
    asked = []
    result = graph.run("VM-AIRBIL", TEXT, approve=lambda req: asked.append(req) or graph.approve_all(req))
    assert result["final"]["type"] == "BILL"
    assert len(asked) == 1 and asked[0]["reminders"][0]["amount"] == 899
    assert len(saved(result)) == 1


def test_graph_saves_nothing_when_user_says_no(monkeypatch):
    monkeypatch.setattr(graph, "complete", scripted(*BILL))
    result = graph.run("VM-AIRBIL", TEXT, approve=graph.decline_all)
    assert saved(result) == []
    assert any(s["kind"] == "confirmation" and not s["approved"] for s in result["steps"])


def test_graph_never_asks_for_a_scam_reminder(monkeypatch):
    monkeypatch.setattr(graph, "complete", scripted(
        {"tool_calls": [call("check_link", url="bit.ly/sbi"), call("add_reminder", title="KYC")]},
        {"final": {"type": "SCAM", "reasons": ["shortener"]}}))
    asked = []
    result = graph.run("VM-SBIKYC", "Update KYC at bit.ly/sbi", approve=lambda r: asked.append(r) or graph.decline_all(r))
    assert asked == [] and saved(result) == []


def test_graph_model_down_ends_unsure(monkeypatch):
    def down(*a, **k):
        raise graph.LLMError("claude CLI failed")
    monkeypatch.setattr(graph, "complete", down)
    assert graph.run("VM-SBIKYC", "Update KYC at bit.ly/sbi")["final"]["type"] == "UNSURE"


def test_graph_step_limit_ends_unsure(monkeypatch):
    replies = [{"tool_calls": [call("check_sender", sender=f"VM-X{i}")]} for i in range(core.MAX_STEPS)]
    monkeypatch.setattr(graph, "complete", scripted(*replies))
    result = graph.run("VM-X", "hello")
    assert result["final"]["type"] == "UNSURE" and result["totals"]["model_calls"] == core.MAX_STEPS
