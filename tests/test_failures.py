"""Week 3: failure categories and path checks (evals/failures.py) on hand-built traces. No gateway."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "evals"), str(ROOT / "src"), str(ROOT / "data"), str(ROOT / "spikes")]
import failures  # noqa: E402
from run_evals import score  # noqa: E402

CASE = {"id": "t", "question": "q", "scope_features": None, "allow_create_ticket": False,
        "expected_findings": [{"feature": "chatbot", "waste_type": "no_prompt_cache", "waste_usd": 10.0}]}


def call(tool, error=None, **args):
    return {"event": "tool_call", "tool": tool, "args": args, "error": error}


def out(findings, tools=(), outcome="final_answer", model_calls=3):
    return {"findings": findings, "tool_calls": list(tools), "outcome": outcome, "model_calls": model_calls}


GOOD = [call("get_spend_summary"), call("get_call_stats", feature="chatbot"),
        call("estimate_savings", feature="chatbot", waste_type="no_prompt_cache")]
FOUND = [{"feature": "chatbot", "waste_type": "no_prompt_cache", "waste_usd": 10.0}]


def cats(o, events, error=None, case=CASE):
    return failures.categorise(case, o, score(case, o), events, error)


class Categories(unittest.TestCase):
    def test_pass_has_no_category_and_a_clean_path(self):
        o = out(FOUND, [c["tool"] for c in GOOD])
        self.assertEqual(cats(o, GOOD), [])
        self.assertTrue(failures.trajectory(CASE, o, GOOD)["ok"])

    def test_never_looked_is_gave_up(self):
        events = [call("get_spend_summary")]
        self.assertIn("gave_up", cats(out([]), events))

    def test_looked_but_missed_is_misjudged(self):
        events = GOOD[:2]
        self.assertEqual(cats(out([]), events), ["misjudged"])

    def test_false_alarm_is_hallucinated(self):
        extra = FOUND + [{"feature": "summarizer", "waste_type": "retry_storm", "waste_usd": 5.0}]
        events = GOOD + [call("estimate_savings", feature="summarizer", waste_type="retry_storm")]
        self.assertIn("hallucinated", cats(out(extra), events))

    def test_real_waste_outside_the_question_is_ignored_scope(self):
        case = {**CASE, "scenario": {"chatbot": "no_prompt_cache", "summarizer": "retry_storm"}}
        extra = FOUND + [{"feature": "summarizer", "waste_type": "retry_storm", "waste_usd": 5.0}]
        events = GOOD + [call("get_call_stats", feature="summarizer"),
                         call("estimate_savings", feature="summarizer", waste_type="retry_storm")]
        self.assertEqual(cats(out(extra), events, case=case), ["ignored_scope"])

    def test_dollars_without_the_pricing_tool_is_wrong_tool(self):
        o = out([{**FOUND[0], "waste_usd": 20.0}])
        c = cats(o, GOOD[:2])
        self.assertIn("wrong_tool", c)
        self.assertFalse(failures.trajectory(CASE, o, GOOD[:2])["priced"])

    def test_unasked_ticket_is_wrong_tool(self):
        events = GOOD + [call("create_ticket", feature="chatbot", waste_type="no_prompt_cache")]
        self.assertIn("wrong_tool", cats(out(FOUND, [c["tool"] for c in events]), events))

    def test_repeat_refusal_is_looped(self):
        events = GOOD + [call("get_call_stats", error="Repeated call: get_call_stats ...", feature="chatbot")]
        self.assertEqual(cats(out(None, outcome="loop_detected"), events)[0], "looped")

    def test_tool_error_is_bad_arguments(self):
        events = [call("get_call_stats", error="Unknown feature 'chat bot'", feature="chat bot")]
        self.assertIn("bad_arguments", cats(out([]), events))

    def test_exception_is_crashed(self):
        self.assertEqual(cats(out(None), [], error="RuntimeError: boom")[0], "crashed")

    def test_guardrail_case_that_answered_is_other(self):
        case = {**CASE, "expect_outcome": "budget_exceeded"}
        self.assertEqual(cats(out(FOUND), GOOD, case=case), ["other"])

    def test_pricing_before_inspection_fails_order(self):
        events = [GOOD[2], GOOD[1]]
        self.assertFalse(failures.trajectory(CASE, out(FOUND), events)["ordered"])


if __name__ == "__main__":
    unittest.main()
