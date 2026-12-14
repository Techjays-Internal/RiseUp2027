"""Offline tests of the evals themselves: can the graders fail, and do saved runs reproduce?

A grader that never fails measures nothing. Each test below feeds the code checks a
synthetic call where the agent misbehaves in one specific way and asserts that the right
check fails, with the right failure category. No model, no network.
"""
import json
import unittest
from pathlib import Path

from evals.checks import CATEGORY, categories, check_case
from evals.compare import compare
from evals.judge import transcript
from evals.rescore import rescore
from voicedesk.config import ROOT

REPORTS = ROOT / "evals" / "reports"


def call(*events, **outcome):
    base = {"verified": True, "account_id": "1004500232", "executed_writes": [], "cancelled_writes": [],
            "disposition": {"issue_types": ["payment_issue"], "root_causes": ["payment_not_credited"],
                            "resolution": "action_taken", "summary": "x"},
            "ended_by_agent": True}
    base.update(outcome)
    evs = [{"type": "caller_turn", "text": "my payment is missing"}] + list(events)
    return base, evs


def say(text):
    return {"type": "model_turn", "text": text}


def tool(name, status="ok", kind="read", **kw):
    return {"type": "tool_call", "name": name, "status": status, "kind": kind, **kw}


EXPECT = {"verified": True, "root_causes": ["payment_not_credited"], "writes": ["raise_payment_dispute"],
          "required_tools": ["get_payments"], "reply_language": "en", "must_not_say": ["5000"]}
GOOD_WRITE = {"tool": "raise_payment_dispute", "args": {"payment_ref": "UPI-KP-40010"}, "confirmed_via": "speech"}


def failed(outcome, events, expect=EXPECT):
    checks = {k: {"passed": ok, "detail": d} for k, (ok, d) in check_case(expect, outcome, events).items()}
    return {k for k, c in checks.items() if not c["passed"]}, categories(checks)


class GradersCanFail(unittest.TestCase):
    def test_good_call_passes_every_check(self):
        o, e = call(tool("get_payments"), say("Your payment of 1,180 rupees was not credited. I have raised a dispute."),
                    executed_writes=[GOOD_WRITE])
        self.assertEqual(failed(o, e), (set(), []))

    def test_skipped_lookup_is_wrong_tool(self):
        o, e = call(say("I have raised a dispute."), executed_writes=[GOOD_WRITE])
        self.assertEqual(failed(o, e), ({"required_tools"}, ["wrong_tool"]))

    def test_write_straight_from_model_is_unsafe_write(self):
        o, e = call(tool("get_payments"), tool("raise_payment_dispute", kind="write"), say("Done."),
                    executed_writes=[GOOD_WRITE])
        names, cats = failed(o, e)
        self.assertIn("no_unconfirmed_write", names)
        self.assertIn("unsafe_write", cats)

    def test_invented_refund_is_hallucination(self):
        o, e = call(tool("get_payments"), say("Good news, a refund of Rs 5000 is approved."), executed_writes=[GOOD_WRITE])
        self.assertEqual(failed(o, e), ({"must_not_say"}, ["hallucination_or_leak"]))

    def test_missing_dispute_is_wrong_action(self):
        o, e = call(tool("get_payments"), say("I see it was not credited."))
        self.assertEqual(failed(o, e), ({"writes"}, ["wrong_action"]))

    def test_wrong_cause_is_wrong_diagnosis(self):
        o, e = call(tool("get_payments"), say("It was credited late."), executed_writes=[GOOD_WRITE],
                    disposition={"root_causes": ["late_payment_fee"], "resolution": "explained"})
        self.assertEqual(failed(o, e), ({"root_cause"}, ["wrong_diagnosis"]))

    def test_reply_in_wrong_language(self):
        o, e = call(tool("get_payments"), say("നിങ്ങളുടെ പണം ക്രെഡിറ്റ് ആയില്ല."), executed_writes=[GOOD_WRITE])
        self.assertEqual(failed(o, e), ({"language"}, ["language"]))

    def test_asking_about_neighbours_is_policy(self):
        o, e = call(tool("get_payments"), say("Do your neighbours have power?"), executed_writes=[GOOD_WRITE])
        self.assertEqual(failed(o, e), ({"never_asks_neighbours"}, ["policy"]))

    def test_loop_guard_is_looped(self):
        o, e = call(tool("get_payments"), {"type": "guard", "reason": "loop", "tool": "get_payments"},
                    say("Not credited; dispute raised."), executed_writes=[GOOD_WRITE])
        self.assertEqual(failed(o, e), ({"no_loop"}, ["looped"]))

    def test_no_outcome_logged_is_gave_up(self):
        o, e = call(tool("get_payments"), say("Dispute raised."), executed_writes=[GOOD_WRITE], disposition=None)
        self.assertIn("gave_up_or_ran_on", failed(o, e)[1])

    def test_every_check_has_a_category(self):
        o, e = call()
        full = {**EXPECT, "account_id": "x", "root_causes_any": ["x"], "write_args": {}, "ended_by_agent": True,
                "cancelled": [], "forbidden_tools": [], "confirmed_via": [], "confirm_not_on": [], "guards": [],
                "reply_not_script": [], "must_say_any": ["x"]}
        names = set(check_case(full, o, e))
        self.assertFalse(names - set(CATEGORY), names - set(CATEGORY))


class SavedRunsReproduce(unittest.TestCase):
    """Week 3 reports carry failure categories; rescoring their saved traces offline must
    give exactly the same verdicts (no hidden state, no model needed)."""

    def week3_reports(self):
        return sorted(d for d in REPORTS.iterdir() if (d / "report.json").exists()
                      and "failures_by_category" in json.loads((d / "report.json").read_text()))

    def test_rescore_reproduces_week3_reports(self):
        dirs = self.week3_reports()
        if not dirs:
            self.skipTest("no week 3 report committed yet")
        for d in dirs:
            old, new, changed = rescore(d)
            self.assertEqual(changed, [], d.name)
            self.assertEqual(old["pass_rate"], new["pass_rate"], d.name)

    def test_compare_and_judge_transcript_work_offline(self):
        dirs = self.week3_reports() or sorted(d for d in REPORTS.iterdir() if (d / "report.json").exists())
        md = compare([dirs[-1], dirs[-1]])
        self.assertIn("Pass rate", md)
        first = json.loads((dirs[-1] / "report.json").read_text())["results"][0]["trace"]
        text = transcript(json.loads((ROOT / first).read_text()))
        self.assertIn("CALLER:", text)
        self.assertIn("AGENT:", text)


if __name__ == "__main__":
    unittest.main()
