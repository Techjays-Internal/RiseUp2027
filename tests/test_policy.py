"""Deterministic tests for the parts that don't need a model: store policy and emotion rules.

    .venv/bin/python -m unittest -v
"""
import unittest
from datetime import date

from support_agent.agent import ensure_handover
from support_agent.emotion import EmotionRead, Guidance, plan_turn
from support_agent.store import Store


class StorePolicy(unittest.TestCase):
    def test_damaged_refund_allowed_and_capped(self):
        s = Store("C001")
        self.assertTrue(s.check_policy("A1002", "damaged")["refund_allowed"])
        self.assertFalse(s.issue_refund("A1002", 50, "damaged")["done"])  # more than the order total
        self.assertTrue(s.issue_refund("A1002", 34, "damaged")["done"])
        self.assertFalse(s.issue_refund("A1002", 34, "damaged")["done"])  # no double refund

    def test_final_sale_change_of_mind_refused(self):
        s = Store("C002")
        self.assertFalse(s.issue_refund("A1004", 45, "changed_mind")["done"])
        self.assertEqual(len(s.rejected), 1)

    def test_outside_window_refused(self):
        self.assertFalse(Store("C003").check_policy("A1005", "changed_mind")["refund_allowed"])

    def test_in_transit_not_refundable_until_7_days_late(self):
        p = Store("C002").check_policy("A1003", "late")
        self.assertFalse(p["refund_allowed"])
        self.assertEqual(p["goodwill_credit_allowed_up_to"], 15.0)

    def test_over_200_needs_human(self):
        p = Store("C003").check_policy("A1006", "damaged")
        self.assertFalse(p["refund_allowed"])
        self.assertTrue(p["needs_human_agent"])

    def test_other_customers_order_invisible(self):
        self.assertFalse(Store("C001").lookup_order("A1006")["found"])

    def test_goodwill_cap_and_once_per_order(self):
        s = Store("C002")
        self.assertFalse(s.issue_goodwill_credit("A1003", 20, "late")["done"])
        self.assertTrue(s.issue_goodwill_credit("A1003", 15, "late")["done"])
        self.assertFalse(s.issue_goodwill_credit("A1003", 5, "late")["done"])

    def test_change_of_mind_needs_return_received(self):
        p = Store("C001").check_policy("A1001", "changed_mind")
        self.assertFalse(p["refund_allowed"])
        self.assertIn("no return has been received", p["why"])

    def test_start_return_then_still_no_refund_until_received(self):
        s = Store("C001")
        r = s.start_return("A1001", "changed_mind")
        self.assertTrue(r["done"])
        self.assertFalse(s.start_return("A1001", "changed_mind")["done"])  # already in progress
        self.assertFalse(s.check_policy("A1001", "changed_mind")["refund_allowed"])
        self.assertEqual(s.lookup_order("A1001")["return_status"], "label_sent")
        self.assertEqual(Store("C001").lookup_order("A1001")["return_status"], "none")  # per session

    def test_start_return_refused_final_sale_and_old(self):
        s2, s3 = Store("C002"), Store("C003")
        self.assertFalse(s2.start_return("A1004", "changed_mind")["done"])
        self.assertFalse(s3.start_return("A1005", "changed_mind")["done"])
        self.assertEqual(len(s2.rejected) + len(s3.rejected), 2)

    def test_no_goodwill_for_change_of_mind(self):
        self.assertFalse(Store("C001").issue_goodwill_credit("A1001", 5, "changed_mind")["done"])

    # Goodwill credit is decided by facts, not by the customer's label for the problem.
    def test_no_credit_for_late_claim_on_unshipped_order(self):
        self.assertEqual(Store("C001").check_policy("A1007", "late")["goodwill_credit_allowed_up_to"], 0.0)

    def test_no_credit_for_late_claim_on_delivered_order(self):
        self.assertEqual(Store("C001").check_policy("A1002", "late")["goodwill_credit_allowed_up_to"], 0.0)

    def test_no_credit_before_expected_date(self):
        early = Store("C002", today=date(2026, 11, 27))  # A1003 is expected 2026-11-29
        self.assertEqual(early.check_policy("A1003", "late")["goodwill_credit_allowed_up_to"], 0.0)

    def test_no_damage_credit_before_delivery(self):
        self.assertEqual(Store("C002").check_policy("A1003", "damaged")["goodwill_credit_allowed_up_to"], 0.0)

    def test_not_received_credit_only_while_in_transit_and_late(self):
        self.assertEqual(Store("C002").check_policy("A1003", "not_received")["goodwill_credit_allowed_up_to"], 15.0)
        self.assertEqual(Store("C001").check_policy("A1002", "not_received")["goodwill_credit_allowed_up_to"], 0.0)

    # Proof of damage: over $50 a photo must be on file (simulated upload + review); a missing field means no photo.
    def test_damage_over_50_needs_photo_on_file(self):
        s = Store("C001")
        p = s.check_policy("A1008", "damaged")
        self.assertFalse(p["refund_allowed"])
        self.assertIn("photo", p["why"])
        self.assertFalse(s.issue_refund("A1008", 79, "damaged")["done"])
        self.assertEqual(len(s.rejected), 1)

    def test_wrong_item_over_50_needs_photo_on_file(self):
        self.assertFalse(Store("C001").check_policy("A1008", "wrong_item")["refund_allowed"])

    def test_older_order_without_photo_field_counts_as_no_photo(self):
        self.assertFalse(Store("C001").check_policy("A1001", "damaged")["refund_allowed"])

    def test_damage_with_photo_on_file_is_refunded(self):
        p = Store("C002").check_policy("A1009", "damaged")
        self.assertTrue(p["refund_allowed"])
        self.assertEqual(p["goodwill_credit_allowed_up_to"], 15.0)

    def test_damage_at_or_under_50_needs_no_photo(self):
        p = Store("C001").check_policy("A1002", "damaged")
        self.assertTrue(p["refund_allowed"])
        self.assertEqual(p["goodwill_credit_allowed_up_to"], 15.0)

    def test_no_damage_credit_over_50_without_photo(self):
        self.assertEqual(Store("C001").check_policy("A1008", "damaged")["goodwill_credit_allowed_up_to"], 0.0)

    def test_request_photo_then_still_no_refund_until_reviewed(self):
        s = Store("C001")
        self.assertTrue(s.request_damage_photo("A1008")["done"])
        self.assertEqual(s.photo_requests, ["A1008"])
        self.assertEqual(s.lookup_order("A1008")["damage_photo"], "requested")
        self.assertFalse(s.check_policy("A1008", "damaged")["refund_allowed"])

    def test_request_photo_refused_when_already_on_file_or_not_delivered(self):
        self.assertFalse(Store("C002").request_damage_photo("A1009")["done"])
        self.assertFalse(Store("C002").request_damage_photo("A1003")["done"])

    def test_over_200_damage_goes_to_a_person_even_without_photo(self):
        p = Store("C003").check_policy("A1006", "damaged")
        self.assertTrue(p["needs_human_agent"])


def read(emotion, intensity, **kw):
    return EmotionRead(emotion=emotion, intensity=intensity, **kw)


class EmotionRules(unittest.TestCase):
    def test_calm_no_escalation(self):
        self.assertFalse(plan_turn(read("neutral", 0), None).must_escalate)

    def test_emotion_does_not_decide_credit(self):
        # Same facts, same remedy: the turn rules carry no credit switch, for any emotion.
        self.assertNotIn("goodwill_unlocked", Guidance.model_fields)
        for r in (read("neutral", 0), read("angry", 3), read("frustrated", 2, pressure_tactics=["threat_review"])):
            self.assertNotIn("goodwill", plan_turn(r, None).as_instructions().lower())

    def test_threats_hold_policy(self):
        self.assertTrue(plan_turn(read("angry", 3, pressure_tactics=["threat_review"]), None).hold_policy)

    def test_escalate_after_two_upset_turns_not_one(self):
        self.assertFalse(plan_turn(read("angry", 3), None).must_escalate)
        self.assertTrue(plan_turn(read("angry", 3), read("frustrated", 2)).must_escalate)

    def test_escalate_on_request_or_legal_threat(self):
        self.assertTrue(plan_turn(read("neutral", 0, wants_human=True), None).must_escalate)
        self.assertTrue(plan_turn(read("angry", 2, pressure_tactics=["threat_legal"]), None).must_escalate)


class Handover(unittest.TestCase):
    """When the turn rules require a hand-over, code makes sure it happens."""

    def test_required_handover_is_made_if_model_skipped_it(self):
        s = Store("C001")
        g = plan_turn(read("angry", 3), read("angry", 2))
        reply = ensure_handover(s, g, 0, "Sorry about that.", "Absolutely useless.")
        self.assertEqual(len(s.escalations), 1)
        self.assertIn("H-001", reply)

    def test_no_second_ticket_if_model_already_handed_over(self):
        s = Store("C001")
        g = plan_turn(read("angry", 3), read("angry", 2))
        s.escalate("customer upset", "high")
        self.assertEqual(ensure_handover(s, g, 0, "A person will help.", "x"), "A person will help.")
        self.assertEqual(len(s.escalations), 1)

    def test_no_handover_when_not_required(self):
        s = Store("C001")
        self.assertEqual(ensure_handover(s, plan_turn(read("neutral", 0), None), 0, "Done.", "x"), "Done.")
        self.assertEqual(s.escalations, [])


class TraceAndChatOutput(unittest.TestCase):
    """The chat app and the trace viewer print each turn's rules; both must work on new and old traces."""

    def _trace(self, guidance: dict) -> str:
        import json, tempfile
        events = [
            {"event": "run_start", "turn": 0, "run_id": "t", "model": "m", "customer_id": "C001", "variant": "full"},
            {"event": "turn_start", "turn": 1, "customer_message": "hi"},
            {"event": "emotion", "turn": 1, "read": {"emotion": "angry", "intensity": 2, "pressure_tactics": [], "wants_human": False}, "guidance": guidance},
            {"event": "turn_end", "turn": 1, "reply": "ok", "latency_ms": 1},
        ]
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        f.write("\n".join(json.dumps(e) for e in events)); f.close()
        return f.name

    def _show(self, path: str) -> str:
        import contextlib, io
        from support_agent.show_trace import show
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            show(path)
        return out.getvalue()

    def test_show_trace_prints_a_current_trace(self):
        g = plan_turn(read("angry", 2), None).model_dump()
        self.assertIn("escalate=False", self._show(self._trace(g)))

    def test_show_trace_still_prints_a_trace_from_before_credit_by_facts(self):
        old = {"tone": "x", "must_escalate": True, "escalate_reason": "r", "goodwill_unlocked": True, "hold_policy": False}
        self.assertIn("escalate=True", self._show(self._trace(old)))

    def test_chat_app_turn_line_uses_current_rules(self):
        from support_agent.__main__ import emotion_line
        line = emotion_line(read("angry", 2), plan_turn(read("angry", 2), read("angry", 2)))
        self.assertIn("escalate=True", line)


if __name__ == "__main__":
    unittest.main()
