"""The Week 2 lesson: numbers must regenerate from committed raw data, on a machine with no model, no key, no cloud."""
import json
import subprocess
import sys
import unittest

from helpers import ROOT

OUTCOME_KEYS = ("incident", "truth", "top1", "top1_ok", "top3", "fix_ok", "false_action", "grounded", "status", "tool_calls", "llm_calls", "conf", "fix")


class Reproducible(unittest.TestCase):
    def test_tables_regenerate_byte_for_byte(self):
        reports = ROOT / "evidence" / "reports"
        names = ("accuracy_table.md", "accuracy_table.csv")
        before = {n: (reports / n).read_bytes() for n in names if (reports / n).exists()}
        self.assertTrue(before, "no committed tables; run make tables")
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_tables.py")], check=True, capture_output=True)
        for n, b in before.items():
            self.assertEqual(b, (reports / n).read_bytes(), f"{n} did not regenerate identically")

    def test_every_llm_variant_replays_from_its_cassette_to_the_same_outcomes(self):
        sys.path.insert(0, str(ROOT))
        from bosops.evalrun import run
        from bosops.variants import VARIANTS
        checked = 0
        for v in VARIANTS:
            committed = ROOT / "evidence" / "results" / f"{v}.json"
            if not committed.exists():
                continue
            replay = run(v, "*", "cassette", out_name=f"_replay-{v}", quiet=True)
            old = {r["incident"]: r for r in json.loads(committed.read_text())["rows"]}
            for r in replay["rows"]:
                for k in OUTCOME_KEYS:
                    self.assertEqual(old[r["incident"]].get(k), r.get(k), f"{v} {r['incident']} {k}")
            checked += 1
        self.assertGreaterEqual(checked, 1)

    def test_committed_audit_logs_have_a_valid_hash_chain(self):
        sys.path.insert(0, str(ROOT))
        from bosops.audit import AuditLog
        from bosops.gate import utcnow
        logs = sorted((ROOT / "evidence" / "audit").glob("*.jsonl"))
        self.assertTrue(logs)
        for f in logs:
            ok, msg = AuditLog(f, utcnow).verify()
            self.assertTrue(ok, f"{f.name}: {msg}")
            events = {json.loads(l)["event"] for l in f.read_text().splitlines()}
            self.assertIn("executed", events)
            self.assertIn("execute_denied", events)   # the denials are evidence too

    def tearDown(self):
        import shutil
        for p in (ROOT / "evidence" / "results").glob("_replay-*.json"):
            p.unlink()
        for p in (ROOT / "evidence" / "traces").glob("_replay-*"):
            shutil.rmtree(p, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
