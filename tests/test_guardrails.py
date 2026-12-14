"""Week 2 Thu: write approval and per-run budget. No gateway: a scripted PydanticAI FunctionModel
plays the model.

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "data"))

from pydantic_ai.messages import ModelResponse, ToolCallPart  # noqa: E402
from pydantic_ai.models.function import AgentInfo, FunctionModel  # noqa: E402

import agent  # noqa: E402
import generate  # noqa: E402
import tools  # noqa: E402

REPORT = {"summary": "done", "findings": []}


def script(steps: list[list[tuple[str, dict]]]):
    """Fake model: step i makes the tool calls in steps[i] (in parallel); after the last step it
    returns the final report through the output tool."""
    def respond(messages, info: AgentInfo) -> ModelResponse:
        i = sum(1 for m in messages if isinstance(m, ModelResponse))
        if i < len(steps):
            return ModelResponse(parts=[ToolCallPart(tool_name=n, args=a) for n, a in steps[i]])
        out_tool = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(tool_name=out_tool, args=REPORT)])
    return FunctionModel(respond)


class GuardrailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="guard_"))
        generate.generate(generate.DEFAULT_SCENARIO, seed=42, out=cls.tmp / "data")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        tools.set_data_path(self.tmp / "data" / "llm_calls.jsonl")
        self._tickets = tools.TICKETS_PATH
        tools.TICKETS_PATH = self.tmp / "tickets.jsonl"
        tools.TICKETS_PATH.unlink(missing_ok=True)

    def tearDown(self):
        tools.TICKETS_PATH = self._tickets

    def events(self, out: dict) -> list[dict]:
        return [json.loads(x) for x in Path(out["trace_path"]).read_text(encoding="utf-8").splitlines()]

    def test_parallel_tickets_each_need_approval(self):
        """Failure-derived (Week 1 bug): three parallel ticket calls. Each is asked about once, in
        order, after the model step; only approved ones are written; the run finishes."""
        calls = [("create_ticket", {"feature": f, "waste_type": w, "summary": "fix"})
                 for f, w in [("chatbot", "no_prompt_cache"), ("ticket-classifier", "overkill_model"),
                              ("summarizer", "retry_storm")]]
        asked = []

        def approve(call):
            asked.append(call.args_as_dict()["feature"])
            return call.args_as_dict()["feature"] == "chatbot"

        out = agent.run("Create tickets for all fixes.", model=script([calls]), approve=approve)
        self.assertEqual(out["outcome"], "final_answer")
        self.assertEqual(asked, ["chatbot", "ticket-classifier", "summarizer"])
        written = tools.TICKETS_PATH.read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(x)["feature"] for x in written], ["chatbot"])
        decisions = [(e["args"]["feature"], e["approved"]) for e in self.events(out) if e["event"] == "approval"]
        self.assertEqual(decisions, [("chatbot", True), ("ticket-classifier", False), ("summarizer", False)])

    def test_denied_ticket_writes_nothing_and_model_is_told(self):
        call = ("create_ticket", {"feature": "chatbot", "waste_type": "no_prompt_cache", "summary": "x"})
        out = agent.run("Create a ticket.", model=script([[call]]), approve=lambda c: False)
        self.assertFalse(tools.TICKETS_PATH.exists())
        returned = [e for e in self.events(out) if e["event"] == "tool_call" and e["tool"] == "create_ticket"]
        self.assertIn("did not approve", returned[0]["result"])

    def test_no_terminal_means_no_ticket(self):
        """Default approver goes through tools.confirm, which refuses without an interactive user."""
        call = ("create_ticket", {"feature": "chatbot", "waste_type": "no_prompt_cache", "summary": "x"})
        old = tools.confirm
        tools.confirm = lambda prompt: False
        try:
            agent.run("Create a ticket.", model=script([[call]]))
        finally:
            tools.confirm = old
        self.assertFalse(tools.TICKETS_PATH.exists())

    def test_budget_stop_returns_partial_report(self):
        steps = [[("get_spend_summary", {})],
                 [("estimate_savings", {"feature": "chatbot", "waste_type": "no_prompt_cache"})],
                 [("get_call_stats", {"feature": "summarizer"})],
                 [("get_call_stats", {"feature": "code-assist"})]]
        out = agent.run("Where are we wasting money?", model=script(steps), max_tokens=400)
        self.assertEqual(out["outcome"], "budget_exceeded")
        self.assertEqual([(f["feature"], f["waste_type"]) for f in out["findings"]],
                         [("chatbot", "no_prompt_cache")])
        self.assertIn("partial report", out["answer"])
        self.assertEqual(self.events(out)[-1]["stop_reason"], "budget_exceeded")

    def test_budget_not_hit_on_normal_run(self):
        out = agent.run("Where are we wasting money?", model=script([[("get_spend_summary", {})]]))
        self.assertEqual(out["outcome"], "final_answer")

    def test_weakened_agent_has_no_estimate_savings(self):
        seen: list[str] = []

        def respond(messages, info: AgentInfo) -> ModelResponse:
            seen.extend(t.name for t in info.function_tools)
            return ModelResponse(parts=[ToolCallPart(tool_name=info.output_tools[0].name, args=REPORT)])
        agent.run("q", model=FunctionModel(respond), drop_tools=("estimate_savings",))
        self.assertNotIn("estimate_savings", seen)
        self.assertIn("get_call_stats", seen)
        self.assertIn("create_ticket", seen)


if __name__ == "__main__":
    unittest.main()
