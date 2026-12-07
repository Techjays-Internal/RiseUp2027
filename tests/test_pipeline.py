"""Offline checks of the scoring code: no GPU, no cloud, no network. `python -m unittest -v`"""
import json, pathlib, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from prompt import build_messages, normalise_prediction  # noqa: E402
import report  # noqa: E402

LABELS = json.loads((ROOT / "data" / "labels.json").read_text())


class Prompt(unittest.TestCase):
    def test_same_prompt_lists_every_label(self):
        sys_msg = build_messages("where is my card?", LABELS)[0]["content"]
        self.assertTrue(all(l in sys_msg for l in LABELS))
        self.assertEqual(len(LABELS), 77)

    def test_normalise_is_lenient_on_format(self):
        for raw in ["card_arrival", " Card_Arrival\n", "`card_arrival`", "card arrival", "Intent: card_arrival", "card_arrival."]:
            self.assertEqual(normalise_prediction(raw, LABELS), "card_arrival", raw)

    def test_normalise_is_strict_on_label_set(self):
        for raw in ["", None, "card_lost", "I think it is about a card"]:
            self.assertEqual(normalise_prediction(raw, LABELS), "invalid", raw)

    def test_longest_label_wins(self):
        self.assertEqual(normalise_prediction("top_up_by_card_charge", LABELS), "top_up_by_card_charge")


class Scoring(unittest.TestCase):
    def test_macro_f1_perfect_and_zero(self):
        self.assertEqual(report.macro_f1(["a", "b"], ["a", "b"], ["a", "b"]), 1.0)
        self.assertEqual(report.macro_f1(["a", "b"], ["b", "a"], ["a", "b"]), 0.0)

    def test_macro_f1_known_value(self):
        # a: tp1 fp0 fn1 -> p1 r.5 f.667 ; b: tp1 fp1 fn0 -> p.5 r1 f.667
        self.assertAlmostEqual(report.macro_f1(["a", "a", "b"], ["a", "b", "b"], ["a", "b"]), 2 / 3, places=6)

    def test_percentiles(self):
        self.assertEqual(report.pct(list(range(1, 101)), 50), 50.5)
        self.assertAlmostEqual(report.pct(list(range(1, 101)), 95), 95.05)

    def test_report_end_to_end_and_cost_method(self):
        with tempfile.TemporaryDirectory() as d:
            raw = pathlib.Path(d) / "raw"
            raw.mkdir()
            recs = [{"id": f"t{i}", "gold": "card_arrival", "pred": "card_arrival" if i < 3 else "invalid",
                     "status": 200, "latency_s": 0.1 * (i + 1), "prompt_tokens": 1000, "completion_tokens": 4}
                    for i in range(4)]
            for model in ("ft", "gemini"):
                (raw / f"{model}.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
                (raw / f"{model}.meta.json").write_text(json.dumps(
                    {"run": model, "model": model, "tag": "quality", "concurrency": 1, "wall_clock_s": 3600 / 1000 * 4}))
            rows = {r["model"]: r for r in report.main(raw, d)}
            self.assertEqual(rows["ft"]["accuracy"], 0.75)
            self.assertEqual(rows["ft"]["invalid_rate"], 0.25)
            # 1000 req/hour on a $1.006/hour GPU -> $1.006 per 1k requests
            self.assertAlmostEqual(rows["ft"]["cost_per_1k_req_usd"], 1.006, places=3)
            # 1000 in x $0.30/M + 4 out x $2.50/M = $0.00031 per request -> $0.31 per 1k
            self.assertAlmostEqual(rows["gemini"]["cost_per_1k_req_usd"], 0.31, places=3)
            self.assertIn("Break-even", (pathlib.Path(d) / "TABLES.md").read_text())


if __name__ == "__main__":
    unittest.main()
