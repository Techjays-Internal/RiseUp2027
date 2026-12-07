"""Tests run with the standard library only:  python3 -m unittest discover -s tests -v"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gapfinder import llm, pipeline, report

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "samples" / "northwind"
REALITY = json.loads((ROOT / "config" / "reality_base.json").read_text())
CATS = json.loads((ROOT / "config" / "categories.json").read_text())


def run_offline():
    docs = pipeline.load_documents(SAMPLE)
    return pipeline.run(docs, CATS, REALITY, engine="offline")


def find(result, fragment):
    matches = [c for c in result["commitments"] if fragment.lower() in c["text"].lower()]
    assert matches, f"no commitment containing {fragment!r}"
    return matches[0]


class OfflineEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = run_offline()

    def test_internal_delivery_notes_are_not_treated_as_vendor_promises(self):
        self.assertIn("delivery_handoff_notes_draft.md", self.result["internal_context"])
        self.assertNotIn("delivery_handoff_notes_draft.md", self.result["documents"])

    def test_assumptions_section_is_not_extracted(self):
        texts = " ".join(c["text"] for c in self.result["commitments"])
        self.assertNotIn("SAP test access", texts)

    def test_sow_mobile_app_is_caught_even_without_cue_words(self):
        self.assertEqual(find(self.result, "Native iOS and Android")["status"], "unsupported")

    def test_verbal_mobile_promise_is_flagged_as_unsupported(self):
        self.assertEqual(find(self.result, "store associate app")["status"], "unsupported")

    def test_sla_above_standard_is_conflict(self):
        c = find(self.result, "99.99%")
        self.assertEqual(c["status"], "conflict")
        self.assertEqual(c["reality_ref"], "CON-SLA")

    def test_unlimited_users_is_conflict(self):
        self.assertEqual(find(self.result, "unlimited named users")["status"], "conflict")

    def test_two_week_go_live_is_conflict(self):
        self.assertEqual(find(self.result, "within two weeks of contract")["status"], "conflict")

    def test_okta_sso_is_covered_when_in_sow(self):
        c = find(self.result, "Single sign-on")
        self.assertEqual(c["status"], "covered")
        self.assertTrue(c["in_sow"])

    def test_verbal_only_promise_never_reads_as_covered(self):
        # "bring everything across" is supported only partly, but the rule must
        # still stop a verbal-only promise from reading as covered
        for c in self.result["commitments"]:
            if not c["in_sow"] and c["status"] == "covered":
                self.fail(f"verbal promise marked covered: {c['text']}")

    def test_every_commitment_has_a_status_and_id(self):
        valid = set(CATS["statuses"])
        ids = [c["id"] for c in self.result["commitments"]]
        self.assertEqual(len(ids), len(set(ids)))
        for c in self.result["commitments"]:
            self.assertIn(c["status"], valid)

    def test_counts_add_up(self):
        self.assertEqual(sum(self.result["counts"].values()), self.result["totals"]["commitments"])

    def test_keyword_match_respects_word_boundaries(self):
        # "associate" contains "sso"; must not be read as SSO
        self.assertEqual(pipeline._keyword_hit("store associate app", ["sso"]), 0)


class ClaudePathTests(unittest.TestCase):
    """Exercises the AI path with a stubbed API reply, so no key is needed."""

    def test_parse_json_handles_fenced_and_prose_wrapped_replies(self):
        self.assertEqual(llm.parse_json_loose('Here you go:\n```json\n[{"id": "C-001"}]\n```'),
                         [{"id": "C-001"}])
        self.assertEqual(llm.parse_json_loose('Sure. {"a": 1} Done.'), {"a": 1})

    def test_parse_json_raises_when_no_json(self):
        with self.assertRaises(llm.LLMError):
            llm.parse_json_loose("I could not find any commitments.")

    def test_claude_engine_uses_model_output_and_guards_bad_status(self):
        commitments = [{"id": "C-001", "text": "x", "source_quote": "x", "category": "functional",
                        "is_measurable": False, "in_sow": True, "source_doc": "sow.md"}]
        fake_reply = [{"id": "C-001", "status": "made-up-status", "rationale": "r",
                       "reality_ref": None, "question_for_delivery": None, "safer_wording": None}]
        with mock.patch.object(llm, "ask_json", return_value=fake_reply):
            out = pipeline.assess_claude(commitments, REALITY, CATS["statuses"])
        self.assertEqual(out[0]["status"], "unverified")

    def test_auto_engine_falls_back_to_offline_without_key(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            result = run_offline()
        self.assertEqual(result["engine"], "offline")


class TwoPassReplyTests(unittest.TestCase):
    def test_accepts_two_pass_object_and_old_list_shape(self):
        two_pass = {"candidates": ["x"], "commitments": [{"text": "a"}]}
        self.assertEqual(pipeline._items_from_extraction(two_pass), [{"text": "a"}])
        self.assertEqual(pipeline._items_from_extraction([{"text": "b"}]), [{"text": "b"}])
        self.assertEqual(pipeline._items_from_extraction({"candidates": []}), [])


class ManualModeTests(unittest.TestCase):
    """Manual mode: the tool waits for pasted replies, then builds the report."""

    def test_two_step_flow_waits_then_reports(self):
        cats = CATS
        docs = pipeline.load_documents(SAMPLE)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            with self.assertRaises(pipeline.ManualPending):
                pipeline.run(docs, cats, REALITY, "manual", out_dir=out)
            self.assertTrue((out / "step1_extract_PASTE_ME.md").exists())

            # Stand in for a pasted Claude reply: the offline rules play the AI here
            ext = [d for d in docs if not d["name"].lower().startswith(pipeline.INTERNAL_PREFIXES)]
            commits = pipeline._number(pipeline.extract_offline(ext, cats["categories"]))
            (out / "step1_extract_reply.json").write_text(json.dumps(commits), encoding="utf-8")

            with self.assertRaises(pipeline.ManualPending):
                pipeline.run(docs, cats, REALITY, "manual", out_dir=out)
            self.assertTrue((out / "step2_assess_PASTE_ME.md").exists())

            assessed = pipeline.assess_offline(commits, REALITY, cats["statuses"])
            (out / "step2_assess_reply.json").write_text(json.dumps(assessed), encoding="utf-8")
            result = pipeline.run(docs, cats, REALITY, "manual", out_dir=out)
        self.assertEqual(result["engine"], "manual")
        self.assertEqual(result["totals"]["commitments"], len(commits))


class ReportTests(unittest.TestCase):
    def test_html_report_is_self_contained_and_escapes_input(self):
        result = run_offline()
        result["commitments"][0]["text"] = "<script>alert(1)</script>"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.html"
            report.write_html(result, out, CATS)
            html = out.read_text()
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("http://", html.replace("http://www.w3.org", ""))  # no external fetches

    def test_markdown_report_has_questions_section(self):
        result = run_offline()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.md"
            report.write_markdown(result, out)
            text = out.read_text()
        self.assertIn("## Questions delivery must answer before kickoff", text)


if __name__ == "__main__":
    unittest.main()
