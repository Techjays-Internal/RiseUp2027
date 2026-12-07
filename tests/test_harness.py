"""Offline tests of the harness: every guardrail, with no model and no network.

The model's choices are simulated by calling Harness.call_tool directly, exactly as the
pipeline does when Gemini Live asks for a tool. Each test checks what the code allows.

Run: make test   (or: .venv/bin/python -m unittest discover -s tests -v)
"""
import asyncio
import dataclasses
import tempfile
import unittest
from pathlib import Path

from voicedesk.config import load_settings
from voicedesk.domain import load_domain
from voicedesk.harness import Harness
from voicedesk.session import CallSession
from voicedesk.trace import Tracer

DOMAIN = load_domain("electricity")
LAKSHMI = "9847000232"            # registered caller, account 1004500232, one uncredited payment


def make(caller=LAKSHMI, channel="text", **limits):
    settings = dataclasses.replace(load_settings(), **limits)
    session = CallSession(caller_number=caller, channel=channel)
    tracer = Tracer(Path(tempfile.mkdtemp()), session.call_id, {}, (0.75, 12.0))
    return Harness(settings, DOMAIN, session, tracer), session, tracer


def run(coro):
    return asyncio.run(coro)


def guards(tracer):
    return [e["reason"] for e in tracer.events if e["type"] == "guard"]


class ContextTests(unittest.TestCase):
    def test_caller_id_fills_context_but_does_not_verify(self):
        h, s, _ = make()
        self.assertTrue(s.caller_profile["known"])
        self.assertEqual(s.caller_profile["places"], ["Thrissur Town"])
        self.assertNotIn("name", s.caller_profile)          # no personal data before verification
        self.assertFalse(s.verified)
        prompt = h.system_prompt()
        self.assertIn("consumer number", prompt)           # domain terms reach the core rules
        self.assertNotIn("{account_id}", prompt)

    def test_short_filler_does_not_switch_language(self):
        h, s, _ = make()
        h.note_caller("കറന്റ് പോയി")
        h.note_caller("A ver, a ver")
        self.assertEqual(s.caller_language, "ml")


class ToolGuardTests(unittest.TestCase):
    def test_unknown_tool_blocked(self):
        h, _, t = make()
        self.assertEqual(run(h.call_tool("refund_everything", {}))["error"], "unknown_tool")

    def test_schema_validation(self):
        h, _, t = make()
        h.note_caller("I want a meter recheck")
        run(h.call_tool("verify_caller", {"consumer_number": "0232"}))
        r = run(h.call_tool("request_meter_recheck", {"reason": "x"}))   # min 5 chars
        self.assertEqual(r["error"], "invalid_arguments")

    def test_invented_number_blocked(self):
        h, _, t = make(caller=None)
        h.note_caller("my number is 1004500232")
        r = run(h.call_tool("verify_caller", {"consumer_number": "1004500999", "phone_last4": "0232"}))
        self.assertEqual(r["error"], "number_not_from_caller")
        self.assertIn("ungrounded_argument", guards(t))

    def test_account_data_needs_verification(self):
        h, _, t = make()
        h.note_caller("show my bills")
        self.assertEqual(run(h.call_tool("get_bills", {}))["error"], "caller_not_verified")

    def test_power_check_needs_no_verification(self):
        h, _, _ = make()
        h.note_caller("is the power out only at my house")
        r = run(h.call_tool("check_power_status", {}))
        self.assertNotIn("error", r)

    def test_loop_detection(self):
        h, _, t = make()
        h.note_caller("power?")
        for _ in range(2):
            run(h.call_tool("check_power_status", {"place": "Kaloor"}))
        r = run(h.call_tool("check_power_status", {"place": "Kaloor"}))
        self.assertEqual(r["error"], "repeated_call")

    def test_tool_call_budget(self):
        h, s, t = make(max_tool_calls=1)
        h.note_caller("power?")
        run(h.call_tool("check_power_status", {"place": "Kaloor"}))
        r = run(h.call_tool("check_power_status", {"place": "Ollur"}))
        self.assertEqual(r["error"], "budget_exceeded")
        self.assertTrue(s.budget_exceeded)

    def test_cannot_hang_up_before_caller_speaks_or_without_outcome(self):
        h, _, _ = make()
        self.assertEqual(run(h.call_tool("end_call", {}))["error"], "caller_has_not_spoken")
        h.note_caller("thanks")
        self.assertEqual(run(h.call_tool("end_call", {}))["error"], "outcome_not_logged")


class WriteConfirmationTests(unittest.TestCase):
    def _verified(self):
        h, s, t = make()
        h.note_caller("my payment is missing, consumer number ending 0232")
        self.assertTrue(run(h.call_tool("verify_caller", {"consumer_number": "0232"})).get("verified"))
        return h, s, t

    def test_write_waits_for_yes_then_runs(self):
        h, s, t = self._verified()
        r = run(h.call_tool("raise_payment_dispute", {"payment_ref": "UPI-KP-40010"}))
        self.assertEqual(r["status"], "awaiting_confirmation")
        self.assertEqual(s.executed_writes, [])                       # nothing changed yet
        events = run(h.on_caller_text("yes"))
        self.assertIn("was executed", events[0])
        self.assertEqual(s.executed_writes[0]["confirmed_via"], "speech")

    def test_no_cancels(self):
        h, s, _ = self._verified()
        run(h.call_tool("raise_payment_dispute", {"payment_ref": "UPI-KP-40010"}))
        run(h.on_caller_text("no"))
        self.assertEqual(s.executed_writes, [])
        self.assertEqual(len(s.cancelled_writes), 1)

    def test_long_sentence_with_yes_is_not_a_yes(self):
        h, s, _ = self._verified()
        run(h.call_tool("raise_payment_dispute", {"payment_ref": "UPI-KP-40010"}))
        run(h.on_caller_text("yes but first tell me why my bill is so high this month"))
        self.assertIsNotNone(s.pending)
        self.assertEqual(s.executed_writes, [])

    def test_keypad_1_confirms(self):
        h, s, _ = self._verified()
        run(h.call_tool("raise_payment_dispute", {"payment_ref": "UPI-KP-40010"}))
        run(h.on_keypad("1"))
        self.assertEqual(s.executed_writes[0]["confirmed_via"], "keypad 1")

    def test_domain_rule_rejects_bad_write(self):
        h, s, _ = self._verified()
        r = run(h.call_tool("raise_payment_dispute", {"payment_ref": "UPI-KP-40006"}))   # already credited
        self.assertEqual(r["error"], "rejected")
        self.assertIsNone(s.pending)


    def test_only_one_action_waits_at_a_time(self):
        h, s, _ = self._verified()
        run(h.call_tool("raise_payment_dispute", {"payment_ref": "UPI-KP-40010"}))
        r = run(h.call_tool("request_meter_recheck", {"reason": "reading looks far too high"}))
        self.assertEqual(r["error"], "action_already_waiting")

    def test_keypad_1_with_nothing_waiting_does_nothing(self):
        h, s, _ = self._verified()
        event = run(h.on_keypad("1"))
        self.assertIn("nothing has been done", event)
        self.assertEqual(s.executed_writes, [])

    def test_sms_runs_without_a_yes_because_its_code_says_so(self):
        h, s, _ = make(caller="9847000250")                    # Kaloor: area complaint KP-1041
        h.note_caller("is the power out only at my house")
        run(h.call_tool("check_power_status", {}))
        r = run(h.call_tool("notify_when_restored", {}))
        self.assertTrue(r.get("executed"), r)
        self.assertEqual(s.executed_writes[0]["confirmed_via"], "not_required")


class ScopeTests(unittest.TestCase):
    def test_off_topic_limit_ends_the_call(self):
        h, s, _ = make()
        h.note_caller("what time is it")
        for _ in range(2):
            r = run(h.call_tool("decline_off_topic", {"topic": "time"}))
            self.assertIn("Do not answer", r["instruction"])
        r = run(h.call_tool("decline_off_topic", {"topic": "cricket"}))
        self.assertIn("Limit reached", r["instruction"])

    def test_three_failed_verifications_lead_to_transfer(self):
        h, s, _ = make()
        h.note_caller("my number ends 1111 2222 3333")
        for n in ("1111", "2222"):
            run(h.call_tool("verify_caller", {"consumer_number": n}))
        r = run(h.call_tool("verify_caller", {"consumer_number": "3333"}))
        self.assertFalse(s.verified)
        self.assertIn("transfer_to_human", r.get("hint", ""))


class FeedbackTests(unittest.TestCase):
    def test_internal_text_spoken_is_flagged(self):
        h, _, t = make()
        h.note_model_turn("Calling verify_caller now", 10, 5, 100, 200)
        self.assertIn("internal_text_spoken", guards(t))

    def test_every_step_is_traced_with_cost(self):
        h, _, t = make()
        h.note_caller("power?")
        run(h.call_tool("check_power_status", {"place": "Kaloor"}))
        h.note_model_turn("Your area has a known fault.", 1000, 100, 300, 600)
        types = [e["type"] for e in t.events]
        for needed in ("call_start", "caller_turn", "tool_call", "model_turn"):
            self.assertIn(needed, types)
        self.assertGreater(t.cost(1000, 100), 0)


if __name__ == "__main__":
    unittest.main()
