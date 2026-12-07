"""Week 2 Wed: context stays bounded at scale, and a looping agent is stopped. No gateway needed:
loop tests use a scripted PydanticAI FunctionModel instead of a real model.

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


def size(obj) -> int:
    return len(json.dumps(obj, default=str))


class ScaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="context_"))
        cls.truth = generate.generate(generate.DEFAULT_SCENARIO, seed=42, out=cls.tmp / "wide", tail_features=60)
        cls.small = cls.tmp / "small"
        generate.generate(generate.DEFAULT_SCENARIO, seed=42, out=cls.small)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def use(self, folder: Path):
        tools.set_data_path(folder / "llm_calls.jsonl")
        tools._rows_cache.clear()
        tools._load_report.clear()

    def test_small_log_summary_lists_everything(self):
        self.use(self.small)
        out = tools.get_spend_summary()
        self.assertEqual(len(out["groups"]), 5)
        self.assertNotIn("other", out)

    def test_wide_log_summary_rolls_up_the_tail(self):
        self.use(self.tmp / "wide")
        out = tools.get_spend_summary()
        self.assertEqual(out["feature_count"], 65)
        self.assertEqual(len(out["groups"]), tools.SUMMARY_TOP_N)
        self.assertEqual(out["other"]["groups"], 65 - tools.SUMMARY_TOP_N)
        listed = sum(g["cost_usd"] for g in out["groups"]) + out["other"]["cost_usd"]
        self.assertAlmostEqual(listed, out["total_cost_usd"], delta=0.05)  # nothing lost in the rollup

    def test_scan_covers_every_feature_in_far_fewer_chars(self):
        self.use(self.tmp / "wide")
        scan = tools.scan_features()
        self.assertEqual(scan["features"], 65)
        per_feature = sum(size(tools.get_call_stats(row[0])) for row in scan["rows"])
        self.assertLess(size(scan), per_feature / 4)
        self.assertLessEqual(size(scan), tools.MAX_RESULT_CHARS)
        # the injected waste is visible in the compact table
        cols = scan["columns"]
        rows = {r[0]: dict(zip(cols, r)) for r in scan["rows"]}
        self.assertEqual(rows["chatbot"]["cache_hit_ratio"], 0.0)
        self.assertGreater(rows["summarizer"]["requests_over_3_attempts"], 0)
        self.assertEqual(rows["ticket-classifier"]["main_model"], "frontier-xl")

    def test_oversized_result_is_capped(self):
        big = {"items": list(range(5000)), "counts": {f"k{i}": i for i in range(500)}, "ok": True}
        capped = tools.cap_result(big)
        self.assertLessEqual(size(capped), tools.MAX_RESULT_CHARS + 200)
        self.assertEqual(capped["items_truncated"], 5000 - tools.MAX_LIST_ITEMS)
        self.assertIn("k499", capped["counts"])  # biggest values kept
        self.assertIs(tools.cap_result({"a": 1})["a"], 1)  # small results untouched


def scripted(calls: list[tuple[str, dict]]):
    """A fake model that makes these tool calls, one per step, then repeats the last one forever."""
    def respond(messages, info: AgentInfo) -> ModelResponse:
        step = sum(1 for m in messages if isinstance(m, ModelResponse))
        name, args = calls[min(step, len(calls) - 1)]
        return ModelResponse(parts=[ToolCallPart(tool_name=name, args=args)])
    return FunctionModel(respond)


class LoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="loop_"))
        generate.generate(generate.DEFAULT_SCENARIO, seed=42, out=cls.tmp)
        tools.set_data_path(cls.tmp / "llm_calls.jsonl")
        tools._rows_cache.clear()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_repeating_the_same_call_stops_the_run(self):
        model = scripted([("get_spend_summary", {}), ("get_call_stats", {"feature": "chatbot"})])
        out = agent.run("Where are we wasting money?", model=model)
        self.assertEqual(out["outcome"], "loop_detected")
        self.assertIn("get_call_stats", out["answer"])
        self.assertIsNone(out["findings"])
        # partial trace survives the stop. Requested: summary, stats (runs), stats (refused), stats (stop)
        self.assertEqual(out["tool_calls"], ["get_spend_summary"] + ["get_call_stats"] * 3)
        self.assertGreaterEqual(out["model_calls"], 3)
        trace = [json.loads(line) for line in Path(out["trace_path"]).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(trace[-1]["stop_reason"], "loop_detected")
        refused = [e for e in trace if e.get("event") == "tool_call" and "repeat" in json.dumps(e)]
        self.assertTrue(refused)

    def test_different_arguments_are_not_a_loop(self):
        timings: dict = {}
        wrapped = agent._instrument(tools.get_call_stats, timings, live=False)
        for feature in ("chatbot", "summarizer", "code-assist"):
            self.assertNotIn("error", wrapped(feature=feature))
        self.assertIn("Repeated call", wrapped(feature="chatbot")["error"])
        with self.assertRaises(agent.LoopDetected):
            wrapped(feature="chatbot")


if __name__ == "__main__":
    unittest.main()
