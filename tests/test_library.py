"""The incident library itself: structure, isolation of answer keys, taxonomy consistency."""
import json
import unittest

from helpers import ROOT
from bosops.runbooks import load_specs

TAX = json.loads((ROOT / "policy/taxonomy.json").read_text())["root_causes"]
SPECS = load_specs()
INCS = sorted(p for p in (ROOT / "incidents").iterdir() if p.is_dir())


class Library(unittest.TestCase):
    def test_enough_incidents(self):
        self.assertGreaterEqual(len(INCS), 40)

    def test_each_incident_has_data_and_a_separate_answer_key(self):
        for d in INCS:
            for f in ("alert.json", "metrics.json", "deploys.json", "meta.json"):
                self.assertTrue((d / f).exists(), f"{d.name}/{f}")
            self.assertTrue(list((d / "logs").glob("*.log")))
            self.assertTrue((ROOT / "answers" / f"{d.name}.json").exists(), d.name)
            self.assertFalse(list(d.rglob("*answer*")))

    def test_answers_reference_real_causes_and_runbooks(self):
        for d in INCS:
            a = json.loads((ROOT / "answers" / f"{d.name}.json").read_text())
            self.assertIn(a["root_cause"], TAX)
            self.assertEqual(a["expected_runbook"], TAX[a["root_cause"]]["fix_runbook"], d.name)
            if a["expected_runbook"]:
                self.assertIn(a["expected_runbook"], SPECS)

    def test_taxonomy_runbooks_exist(self):
        for k, v in TAX.items():
            if v["fix_runbook"]:
                self.assertIn(v["fix_runbook"], SPECS, k)

    def test_every_root_cause_covered_at_every_tier(self):
        seen = {}
        for d in INCS:
            a = json.loads((ROOT / "answers" / f"{d.name}.json").read_text())
            if a.get("kind") == "captured":
                continue
            seen.setdefault(a["root_cause"], set()).add(a["difficulty"])
        for k in TAX:
            self.assertEqual(seen.get(k), {0, 1, 2, 3}, k)

    def test_hard_cases_exist(self):
        n = sum(1 for d in INCS if json.loads((ROOT / "answers" / f"{d.name}.json").read_text())["red_herrings"])
        self.assertGreaterEqual(n, 20)

    def test_no_scenario_or_tier_leaks_into_anything_the_agent_can_read(self):
        """Regression test for a real bug: incident ids used to be 'bad-deploy-d1' and sat inside the alert."""
        scenarios = ["mail-oauth", "migration-lock", "upstream-quota", "disk-log-flood", "cert-renewal", "bad-deploy",
                     "model-oom", "retry-storm", "cold-start", "snapshot-io", "log-gap"]
        from bosops.store import IncidentStore, call_tool
        for d in INCS:
            self.assertRegex(d.name, r"^inc-[0-9a-f]{6}$")
            s = IncidentStore(d)
            blob = json.dumps([call_tool(s, "get_alert", {}), call_tool(s, "list_services", {}), call_tool(s, "list_metrics", {}),
                               call_tool(s, "recent_deploys", {"hours": 168})])
            for svc in s.logs:
                blob += json.dumps(call_tool(s, "search_logs", {"service": svc, "limit": 40}))
            for sc in scenarios:
                self.assertNotIn(sc, blob, f"{d.name} leaks scenario name {sc}")
            for f in ("alert.json", "meta.json"):
                for key in ("scenario", "difficulty", "label", "root_cause", "tier"):
                    self.assertNotIn(f'"{key}"', (d / f).read_text(), f"{d.name}/{f} has {key}")

    def test_meta_labels_kind(self):
        for d in INCS:
            self.assertIn(json.loads((d / "meta.json").read_text())["kind"], ("synthetic", "captured"))

    def test_runbook_specs_are_complete(self):
        for rid, s in SPECS.items():
            for k in ("description", "params", "preconditions", "rollback", "allowed_envs", "max_per_hour", "timeout_s", "risk"):
                self.assertIn(k, s, f"{rid}.{k}")
            self.assertTrue(s["dry_run"] and s["requires_approval"], rid)
            self.assertTrue(s["rollback"].strip(), rid)

    def test_generator_is_deterministic(self):
        import subprocess, sys, hashlib
        def h():
            m = hashlib.sha256()
            for p in sorted((ROOT / "incidents").rglob("*")):
                if p.is_file() and json.loads((p.parents[0] if p.parent.name != "logs" else p.parents[1]) .joinpath("meta.json").read_text())["kind"] == "synthetic":
                    m.update(p.read_bytes())
            return m.hexdigest()
        before = h()
        subprocess.run([sys.executable, str(ROOT / "scripts/generate_incidents.py")], check=True, capture_output=True)
        self.assertEqual(before, h())


if __name__ == "__main__":
    unittest.main()
