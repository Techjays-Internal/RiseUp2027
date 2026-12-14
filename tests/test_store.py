import json
import unittest
from pathlib import Path

from helpers import ROOT
from bosops.store import IncidentStore, ToolError, call_tool, TOOL_SPECS

from helpers import by_label
INC = by_label("migration-lock-d0")


class StoreSafety(unittest.TestCase):
    def setUp(self):
        self.s = IncidentStore(INC)

    def test_only_allowlisted_tools_callable(self):
        for bad in ("execute_runbook", "approve", "__init__", "os.system", "load", "dir"):
            with self.assertRaises(ToolError):
                call_tool(self.s, bad, {})

    def test_all_tools_are_pure_reads(self):
        before = {p: p.read_bytes() for p in INC.rglob("*") if p.is_file()}
        call_tool(self.s, "get_alert", {})
        call_tool(self.s, "list_services", {})
        call_tool(self.s, "list_metrics", {})
        call_tool(self.s, "search_logs", {"service": "brain", "query": "lock"})
        call_tool(self.s, "get_metric", {"name": "postgres_active_locks"})
        call_tool(self.s, "recent_deploys", {"hours": 24})
        after = {p: p.read_bytes() for p in INC.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_path_traversal_service_name(self):
        for bad in ("../../answers/migration-lock-d0", "../alert", "/etc/passwd", "brain/../../x"):
            with self.assertRaises(ToolError):
                call_tool(self.s, "search_logs", {"service": bad})

    def test_answer_key_not_reachable(self):
        blob = json.dumps(call_tool(self.s, "search_logs", {"service": "brain"})) + json.dumps(call_tool(self.s, "get_alert", {}))
        self.assertNotIn("expected_runbook", blob)
        self.assertNotIn("migration_lock_stuck_consumer", blob)
        self.assertFalse((INC / "answer.json").exists())
        self.assertFalse(list(INC.rglob("*answer*")))

    def test_output_is_capped(self):
        r = call_tool(self.s, "search_logs", {"service": "brain", "limit": 100000})
        self.assertLessEqual(len(r["lines"]), 40)

    def test_bad_regex_and_long_pattern(self):
        with self.assertRaises(ToolError):
            call_tool(self.s, "search_logs", {"service": "brain", "query": "("})
        with self.assertRaises(ToolError):
            call_tool(self.s, "search_logs", {"service": "brain", "query": "a" * 500})

    def test_arg_error_text_is_python_version_independent(self):
        """Regression: this text used to come from Python's own TypeError and differed between 3.9 and 3.14,
        which changed the next LLM request and broke cassette replay on another Python."""
        with self.assertRaises(ToolError) as cm:
            call_tool(self.s, "get_alert", {"id": "x"})
        self.assertEqual(str(cm.exception), "bad arguments for get_alert: IncidentStore.get_alert() got an unexpected keyword argument 'id'")
        with self.assertRaises(ToolError) as cm:
            call_tool(self.s, "search_logs", {})
        self.assertIn("missing required argument(s): service", str(cm.exception))
        with self.assertRaises(ToolError) as cm:
            call_tool(self.s, "search_logs", {"service": "brain", "limit": "abc"})
        self.assertEqual(str(cm.exception), "bad arguments for search_logs: ValueError")

    def test_unknown_args_rejected(self):
        with self.assertRaises(ToolError):
            call_tool(self.s, "get_alert", {"id": "x"})

    def test_evidence_ids_are_stable_and_resolvable(self):
        r = call_tool(self.s, "search_logs", {"service": "postgres", "query": "waiting"})
        for l in r["lines"]:
            _, svc, n = l["evidence_id"].split(":")
            self.assertEqual(self.s.logs[svc][int(n) - 1], l["line"])


if __name__ == "__main__":
    unittest.main()
