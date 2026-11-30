"""The PydanticAI agent driven by a scripted model. Skipped if the framework is not installed.

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from finance_agent import db  # noqa: E402
from finance_agent.tools import ToolContext  # noqa: E402

try:
    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import FunctionModel

    from finance_agent import pydantic_agent
    AVAILABLE = True
except Exception:  # not installed, or blocked on this machine
    AVAILABLE = False

SETTINGS = SimpleNamespace(model="fake", max_steps=4, base_url="", api_key="", timeout_s=5)


def scripted(parts_per_call):
    replies = list(parts_per_call)

    def respond(messages, info):
        return ModelResponse(parts=replies.pop(0))

    return FunctionModel(respond)


@unittest.skipUnless(AVAILABLE, "pydantic-ai is not installed")
class PydanticAgentTests(unittest.TestCase):
    def ctx(self):
        return ToolContext(conn=db.connect(":memory:"), today=date(2026, 12, 4))

    def test_tool_call_then_answer(self):
        ctx = self.ctx()
        model = scripted([
            [ToolCallPart("add_transaction", {"amount": 200, "type": "expense", "category": "food"})],
            [TextPart("Recorded Rs 200 under food.")],
        ])
        result = pydantic_agent.run("spent 200 on lunch", ctx, SETTINGS, echo=False, model=model)
        self.assertEqual(result.stopped, "done")
        self.assertEqual(result.answer, "Recorded Rs 200 under food.")
        self.assertEqual(db.all_transactions(ctx.conn)[0]["amount"], 200.0)
        self.assertEqual([s["kind"] for s in result.trace.steps], ["model", "tool", "model"])

    def test_guardrail_still_applies_through_the_framework(self):
        ctx = self.ctx()
        model = scripted([
            [ToolCallPart("add_transaction", {"amount": 500, "type": "expense", "category": "groceries"})],
            [TextPart("How much did the groceries cost?")],
        ])
        result = pydantic_agent.run("I bought some groceries", ctx, SETTINGS, echo=False, model=model)
        self.assertEqual(db.all_transactions(ctx.conn), [])
        self.assertFalse(result.trace.steps[1]["result"]["ok"])

    def test_step_limit(self):
        call = [ToolCallPart("get_summary", {"start_date": "2026-12-01", "end_date": "2026-12-04"})]
        result = pydantic_agent.run("how much?", self.ctx(), SETTINGS, echo=False, model=scripted([call] * 10))
        self.assertEqual(result.stopped, "max_steps")


if __name__ == "__main__":
    unittest.main()
