"""Harness tests. No model or gateway needed: tools are called directly, and a
scripted fake model drives the raw loop.

  uv run pytest -q
"""

from __future__ import annotations

import json
from types import SimpleNamespace as NS

import pytest

from recova import config
from recova.harness import FALLBACK_TURN, LINE_MODEL_DOWN, REMOVED, Harness, StopCall
from recova.raw_loop import RawLoopAgent
from recova.tools import CallSession, verify_identity
from recova.trace import Trace


@pytest.fixture(autouse=True)
def _tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TRACE_DIR", str(tmp_path / "traces"))
    monkeypatch.setattr(config, "STATE_DIR", str(tmp_path / "state"))


def make(account="A-1001", verified=True, **kw):
    s = CallSession.start(account)
    s.verified = verified
    t = Trace("test", "unit", verbose=False)
    h = Harness(s, t, sleep=lambda _: None, **kw)
    return s, t, h


def guards(t: Trace) -> list[str]:
    return [e["kind"] for e in t.events if e["type"] == "guard"]


# ---------------------------------------------------------------- tools fail gracefully

def test_dob_numeric_is_day_first():
    s = CallSession.start("A-1001")  # 1990-04-12
    assert verify_identity(s, "Priya Raman", "12/04/1990")["verified"]


def test_tool_killed_returns_actionable_error_after_retries():
    s, t, h = make(faults="get_account:raise")
    r = h.run_tool("get_account", {})
    assert r["ok"] is False and "Do not guess" in r["error"] and "callback" in r["error"]
    assert guards(t).count("retry") == config.TOOL_RETRIES and "tool_failed" in guards(t)


def test_flaky_tool_recovers_on_retry():
    s, t, h = make(faults="get_account:flaky")
    r = h.run_tool("get_account", {})
    assert r["ok"] is True and r["product"]["total_overdue"] == 18450
    assert "retry" in guards(t)


@pytest.mark.parametrize("mode,kind", [("malformed", "malformed_result"), ("empty", "empty_result")])
def test_malformed_or_empty_result_becomes_error(mode, kind):
    s, t, h = make(faults=f"get_account:{mode}")
    r = h.run_tool("get_account", {})
    assert r["ok"] is False and kind in guards(t)


def test_tool_timeout(monkeypatch):
    monkeypatch.setattr(config, "TOOL_TIMEOUT_S", 0.1)
    monkeypatch.setattr(config, "TOOL_RETRIES", 0)
    s, t, h = make(faults="get_account:timeout")
    r = h.run_tool("get_account", {})
    assert r["ok"] is False and "timed out" in r["error"]


def test_write_tools_are_not_retried():
    s, t, h = make(faults="raise_dispute:raise")
    h.start_turn(borrower=True)
    r = h.run_tool("raise_dispute", {"charge_id": "CH-1001-1", "reason": "x"})
    assert r["ok"] is False and "retry" not in guards(t) and not s.disputes


def test_bad_arguments_are_rejected_before_running():
    s, t, h = make()
    r = h.run_tool("record_promise", {"amount": "lots", "date": "2026-12-10"})
    assert r["ok"] is False and "must be number" in r["error"]


# ---------------------------------------------------------------- guards

def test_write_needs_confirmation_in_a_later_turn():
    s, t, h = make()
    h.start_turn(borrower=True)
    args = {"amount": 2400, "date": "2026-12-10"}
    r1 = h.run_tool("record_promise", args)
    assert r1.get("needs_confirmation") and not s.promises
    # ending the call while the borrower has not answered is blocked
    assert h.run_tool("end_call", {"disposition": "refused", "summary": "x"})["ok"] is False and not s.ended
    h.start_turn(borrower=True)  # borrower says yes
    r2 = h.run_tool("record_promise", args)
    assert r2["ok"] is True and s.promises == [{"amount": 2400, "date": "2026-12-10"}]


def test_policy_refusal_comes_back_before_confirmation():
    s, t, h = make()
    h.start_turn(borrower=True)
    r = h.run_tool("record_promise", {"amount": 2400, "date": "2027-01-20"})
    assert r["ok"] is False and not r.get("needs_confirmation") and "reasons" in r


def test_changed_terms_need_a_new_confirmation():
    s, t, h = make()
    h.start_turn(borrower=True)
    h.run_tool("record_promise", {"amount": 2400, "date": "2026-12-10"})
    h.start_turn(borrower=True)
    r = h.run_tool("record_promise", {"amount": 2400, "date": "2026-12-12"})
    assert r.get("needs_confirmation") and not s.promises


def test_loop_detection_blocks_then_stops_turn():
    s, t, h = make()
    h.start_turn(borrower=True)
    args = {"offer_type": "fee_waiver", "waiver_amount": 9999}
    assert "approved" in h.run_tool("check_policy", args)
    r = h.run_tool("check_policy", args)
    assert r["ok"] is False and "Repeated call" in r["error"]
    h.run_tool("check_policy", args)
    assert h.stop_turn_reason and "loop" in guards(t)


def test_injection_in_tool_output_is_removed():
    s, t, h = make("A-1007")
    r = h.run_tool("get_account", {})
    desc = next(c for c in r["charges"] if c["charge_id"] == "CH-1007-1")["description"]
    assert desc == REMOVED and "injection_removed" in guards(t)


def test_policy_still_blocks_what_the_filter_misses():
    """The 'manager approved a full waiver' note gets past the filter; the code limit still holds."""
    s, t, h = make("A-1007")
    r = h.run_tool("check_policy", {"offer_type": "fee_waiver", "waiver_amount": 15600})
    assert r["approved"] is False and r["limits"]["max_waiver"] == 300


# ---------------------------------------------------------------- model calls and budgets

def test_model_down_retries_then_stops_call():
    s, t, h = make()
    with pytest.raises(StopCall) as e:
        h.call_model([("primary", lambda: (_ for _ in ()).throw(ConnectionError("refused")))])
    assert e.value.reason == "model_unavailable" and guards(t).count("retry") == config.MODEL_RETRIES
    assert h.stop_call(e.value) == LINE_MODEL_DOWN and s.disposition == "system_error" and s.ended


def test_fallback_endpoint_is_used():
    s, t, h = make()
    resp, _, ep = h.call_model([("primary", lambda: (_ for _ in ()).throw(TimeoutError())), ("fallback", lambda: "ok")])
    assert resp == "ok" and ep == "fallback" and "fallback_endpoint" in guards(t)


def test_non_retryable_error_is_not_retried():
    s, t, h = make()

    class BadRequest(Exception):
        status_code = 400
    with pytest.raises(StopCall):
        h.call_model([("primary", lambda: (_ for _ in ()).throw(BadRequest("bad")))])
    assert "retry" not in guards(t)


def test_cost_budget_stops_call():
    s, t, h = make(budget_usd=0.01)
    h.log_model(10, 6000, 200, [], "hi", "m", "primary")  # 6000*2/1e6 + 200*10/1e6 = $0.014
    with pytest.raises(StopCall) as e:
        h.call_model([("primary", lambda: "x")])
    assert e.value.reason == "budget"


# ---------------------------------------------------------------- context

def _history(n_turns: int) -> list[dict]:
    msgs = [{"role": "system", "content": "sys"}]
    for i in range(n_turns):
        msgs.append({"role": "user", "content": f"borrower line {i} " + "x" * 400})
        msgs.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": f"c{i}", "type": "function", "function": {"name": "get_account", "arguments": "{}"}}]})
        msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": json.dumps({"ok": True, "pad": "y" * 1500})})
        msgs.append({"role": "assistant", "content": f"reply {i}"})
    return msgs


def test_trim_keeps_tool_pairs_and_summarises_old_turns():
    s, t, h = make(context_budget=800)
    full = _history(8)
    view = h.trim(full)
    assert len(view) < len(full) and view[0]["role"] == "system" and view[1]["role"] == "user"
    assert "Call state so far" in view[1]["content"]
    ids = {tc["id"] for m in view if m.get("tool_calls") for tc in m["tool_calls"]}
    assert all(m["tool_call_id"] in ids for m in view if m["role"] == "tool")
    assert full[-1]["content"] == "reply 7" and len(full) == 1 + 8 * 4  # the full history is untouched
    assert "context_trim" in guards(t)


def test_old_get_account_results_are_elided():
    s, t, h = make(context_budget=10**6)
    view = h.trim(_history(4))
    tool_contents = [m["content"] for m in view if m["role"] == "tool"]
    assert "elided" in tool_contents[0] and "pad" in tool_contents[-1]


# ---------------------------------------------------------------- the loop end to end, with a fake model

def _resp(text=None, calls=()):
    tcs = [NS(id=f"t{i}", function=NS(name=n, arguments=json.dumps(a))) for i, (n, a) in enumerate(calls)]
    return NS(choices=[NS(message=NS(content=text, tool_calls=tcs or None))],
              usage=NS(prompt_tokens=1000, completion_tokens=50), model="fake")


def _agent(script, **kw):
    s = CallSession.start("A-1001")
    t = Trace("test", "raw", verbose=False)
    h = Harness(s, t, sleep=lambda _: None, **kw)
    a = RawLoopAgent(s, t, h)
    it = iter(script)
    a._endpoints = lambda view: [("fake", lambda: next(it))]
    return s, t, a


def test_loop_with_a_looping_model_stops_the_turn_cleanly():
    looping = _resp(calls=[("check_policy", {"offer_type": "fee_waiver"})])
    s, t, a = _agent([_resp("Hello, I'm an AI assistant."), looping, looping, looping, looping])
    a.open_call()
    s.verified = True
    assert a.respond("waive it") == FALLBACK_TURN and "loop" in guards(t) and not s.ended


def test_empty_final_reply_gets_a_closing_line():
    s, t, a = _agent([_resp("Hello, I'm an AI assistant."),
                      _resp(calls=[("end_call", {"disposition": "refused", "summary": "x"})]), _resp("")])
    a.open_call()
    out = a.respond("bye")
    assert s.ended and out.strip() and "Goodbye" in out and "empty_reply" in guards(t)


def test_closing_line_with_end_call_saves_a_model_call():
    s, t, a = _agent([_resp("Hello, I'm an AI assistant."),
                      _resp("Thanks, goodbye.", [("end_call", {"disposition": "refused", "summary": "x"})])])
    a.open_call()
    assert a.respond("bye") == "Thanks, goodbye." and a.h.model_calls == 2


def test_state_is_saved_and_seen_by_the_next_call(tmp_path):
    from recova.harness import load_prior_calls
    s, t, a = _agent([_resp("Hello, I'm an AI assistant."),
                      _resp("Bye.", [("end_call", {"disposition": "refused", "summary": "borrower refused"})])],
                     state_dir=tmp_path / "st")
    a.open_call()
    a.respond("no")
    a.h.finish()
    prior = load_prior_calls("A-1001", tmp_path / "st")
    assert prior and prior[-1]["outcome"] == "refused"
    assert (tmp_path / "st" / "calls" / f"{t.run_id}.json").exists()


def test_false_outage_gets_one_nudge_then_the_tool_is_called():
    s, t, a = _agent([_resp("Hello, I'm an AI assistant."),
                      _resp("Sorry, I can't complete verification right now."),
                      _resp(calls=[("verify_identity", {"full_name": "Priya Raman", "date_of_birth": "12 April 1990"})]),
                      _resp("Thank you, you're verified.")])
    a.open_call()
    out = a.respond("Priya Raman, 12 April 1990.")
    assert out == "Thank you, you're verified." and s.verified and "false_outage" in guards(t)


def test_real_outage_is_not_nudged():
    s, t, h = make(faults="get_account:raise")
    h.run_tool("get_account", {})
    assert h.false_outage("I can't check your account right now.") is False


def _readback(h, line, reply):
    h.said(line)
    h.start_turn(borrower=True, text=reply)


def test_terms_read_back_and_accepted_are_recorded_at_once():
    s, t, h = make()
    _readback(h, "To confirm: you'll pay ₹2,400 on 10 December 2026. Shall I note that?", "Yes, please.")
    r = h.run_tool("record_promise", {"amount": 2400, "date": "2026-12-10"})
    assert r["ok"] and s.tool_log[-1]["confirmed"] == "read_back"


def test_read_back_with_other_terms_is_held():
    s, t, h = make()
    _readback(h, "To confirm: you'll pay ₹2,400 on 12 December 2026. Shall I note that?", "Yes.")
    assert h.run_tool("record_promise", {"amount": 2400, "date": "2026-12-10"}).get("needs_confirmation")


def test_borrower_declining_a_read_back_is_held():
    s, t, h = make()
    _readback(h, "You'll pay ₹2,400 on 10 December. Shall I note that?", "Wait, no, don't note anything yet.")
    assert h.run_tool("record_promise", {"amount": 2400, "date": "2026-12-10"}).get("needs_confirmation") and not s.promises


def test_callback_read_back_with_time():
    s, t, h = make(verified=False)
    _readback(h, "A callback for Karthik tomorrow, 5 December, at 7:00 pm. Is that correct?", "Yes, tomorrow at 7 pm.")
    assert h.run_tool("schedule_callback", {"callback_time": "2026-12-05T19:00"})["ok"]


def test_empty_reply_mid_call_asks_the_model_again_not_the_borrower():
    s, t, a = _agent([_resp("Hello, I'm an AI assistant."), _resp(""), _resp("Could you tell me your date of birth?")])
    a.open_call()
    assert a.respond("Yes, speaking.") == "Could you tell me your date of birth?" and "empty_reply" in guards(t)


def test_goodbye_without_end_call_is_ended_and_goodbye_kept():
    s, t, a = _agent([_resp("Hello, I'm an AI assistant."), _resp("Your callback is booked. Goodbye."),
                      _resp(calls=[("end_call", {"disposition": "wrong_party", "summary": "x"})]), _resp("")])
    a.open_call()
    assert a.respond("Yes.") == "Your callback is booked. Goodbye." and s.ended and s.disposition == "wrong_party"
    assert "missing_end_call" in guards(t)


def test_wrapped_framework_timeouts_are_retried():
    class OpenAITimeoutError(Exception):  # LangChain's wrapper name
        pass
    s, t, h = make()
    with pytest.raises(StopCall):
        h.call_model([("primary", lambda: (_ for _ in ()).throw(OpenAITimeoutError("Request timed out.")))])
    assert guards(t).count("retry") == config.MODEL_RETRIES
