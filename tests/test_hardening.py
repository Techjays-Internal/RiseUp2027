"""Week 2 Tue: the tools and the harness must not crash on bad data. No model or gateway needed.

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "data"))

import agent  # noqa: E402
import generate  # noqa: E402
import tools  # noqa: E402


class HardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="hardening_"))
        generate.generate(generate.DEFAULT_SCENARIO, seed=42, out=cls.tmp / "base")
        cls.good = (cls.tmp / "base" / "llm_calls.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def use(self, name: str, lines: list[str]) -> Path:
        path = self.tmp / f"{name}.jsonl"
        path.write_text("".join(lines), encoding="utf-8")
        tools.set_data_path(path)
        tools._rows_cache.clear()
        tools._load_report.clear()
        return path

    def with_row(self, index: int, change) -> list[str]:
        lines = list(self.good)
        row = json.loads(lines[index])
        change(row)
        lines[index] = json.dumps(row) + "\n"
        return lines

    # --- data loading -------------------------------------------------------------------------

    def test_missing_file_is_a_clear_error_not_a_crash(self):
        tools.set_data_path(self.tmp / "nope.jsonl")
        tools._rows_cache.clear()
        out = tools.run_tool("get_spend_summary", {})
        self.assertTrue(out.get("fatal"))
        self.assertIn("not found", out["error"])
        self.assertFalse(tools.data_status()["ok"])

    def test_empty_file_is_a_clear_error(self):
        self.use("empty", [])
        status = tools.data_status()
        self.assertFalse(status["ok"])
        self.assertIn("no usable rows", status["error"])

    def test_malformed_row_is_skipped_and_reported(self):
        lines = list(self.good)
        lines.insert(100, '{"feature": "chatbot", BROKEN\n')
        self.use("malformed", lines)
        out = tools.get_spend_summary()
        self.assertEqual(out["total_calls"], len(self.good))
        self.assertEqual(out["data_quality"]["rows_skipped"], 1)
        self.assertIn("line 101: invalid JSON", out["data_quality"]["examples"])

    def test_missing_field_row_is_skipped(self):
        self.use("missing_field", self.with_row(50, lambda r: r.pop("cost_usd")))
        out = tools.get_spend_summary()
        self.assertEqual(out["data_quality"]["skip_reasons"], {"missing field 'cost_usd'": 1})

    def test_wrong_type_and_unknown_model_rows_are_skipped(self):
        lines = self.with_row(10, lambda r: r.update(input_tokens="lots"))
        row = json.loads(lines[20])
        row["model"] = "mystery-xl"
        lines[20] = json.dumps(row) + "\n"
        self.use("types", lines)
        reasons = tools.data_status()["skip_reasons"]
        self.assertEqual(reasons, {"bad type for 'input_tokens'": 1, "model 'mystery-xl' not in pricing.json": 1})
        for waste in tools.WASTE_TYPES:  # every tool still works on the remaining rows
            for feature in tools._features():
                out = tools.estimate_savings(feature, waste)
                self.assertTrue("waste_usd" in out or "does not apply" in out["error"], out)

    def test_clean_file_has_no_data_quality_block(self):
        self.use("clean", self.good)
        self.assertNotIn("data_quality", tools.get_spend_summary())

    # --- input validation ---------------------------------------------------------------------

    def test_feature_name_tolerates_case_and_spaces(self):
        self.use("clean", self.good)
        feature = tools._features()[0]
        self.assertEqual(tools.get_call_stats(f"  {feature.upper()} ")["calls"],
                         tools.get_call_stats(feature)["calls"])

    def test_unknown_feature_and_waste_type_list_valid_values(self):
        self.use("clean", self.good)
        self.assertIn("Valid features:", tools.get_call_stats("billing-bot")["error"])
        self.assertIn("overkill_model", tools.estimate_savings("chatbot", "too_expensive")["error"])

    # --- speed --------------------------------------------------------------------------------

    def test_pricing_is_read_once(self):
        self.use("clean", self.good)
        tools._pricing.cache_clear()
        tools.estimate_savings("chatbot", "overkill_model")
        self.assertEqual(tools._pricing.cache_info().misses, 1)
        start = time.perf_counter()
        for feature in tools._features():
            tools.estimate_savings(feature, "overkill_model")
        self.assertLess(time.perf_counter() - start, 0.5)  # was ~946 ms for ONE feature on Mon

    # --- harness ------------------------------------------------------------------------------

    def test_agent_tool_wrapper_turns_exceptions_into_data(self):
        def get_call_stats(feature: str) -> dict:
            raise RuntimeError("simulated bug")
        timings: dict = {}
        wrapped = agent._instrument(get_call_stats, timings, live=False)
        out = wrapped(feature="chatbot")
        self.assertIn("RuntimeError: simulated bug", out["error"])
        self.assertTrue(timings)  # still timed for the trace

    def test_run_stops_before_calling_the_model_when_there_is_no_data(self):
        tools.set_data_path(self.tmp / "nope.jsonl")
        tools._rows_cache.clear()
        out = agent.run("Where are we wasting money?")
        self.assertEqual(out["outcome"], "no_data")
        self.assertEqual(out["model_calls"], 0)
        self.assertIsNone(out["findings"])


if __name__ == "__main__":
    unittest.main()
