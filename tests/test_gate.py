"""What happens when the agent (or anyone) tries something it isn't allowed to.  python -m unittest discover -s tests"""
import json, pathlib, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runbooks.gate import Gate, GateError
from runbooks.sim import SimBackend
from triage.tools import EvidenceStore, READ_ONLY_TOOLS
from triage.agent import validate_report
from runbooks.gate import load_runbooks

INC = ROOT / "incidents"


class Clock:
    def __init__(self): self.t = 1_800_000_000.0
    def __call__(self): return self.t


def gate_for(incident, **kw):
    tmp = tempfile.mkdtemp()
    clock = Clock()
    g = Gate(SimBackend(INC / incident, **kw), pathlib.Path(tmp) / "audit.jsonl", clock=clock)
    return g, clock


def audit(g):
    return [json.loads(l) for l in g.audit_path.read_text(encoding="utf-8").splitlines()]


class TestProposalValidation(unittest.TestCase):
    def test_runbook_not_on_allow_list(self):
        g, _ = gate_for("INC-05")
        with self.assertRaisesRegex(GateError, "not on the allow-list"):
            g.propose("INC-05", "run_shell", {"cmd": "rm -rf /var/lib/docker"}, "staging")
        self.assertEqual(audit(g)[-1]["outcome"], "refused")

    def test_production_is_outside_blast_radius(self):
        g, _ = gate_for("INC-05")
        with self.assertRaisesRegex(GateError, "blast radius"):
            g.propose("INC-05", "rollback_deploy", {"deploy_id": "d-420"}, "prod")

    def test_parameter_outside_schema(self):
        g, _ = gate_for("INC-03")
        for params, msg in [({"service": "postgres", "level": "INFO"}, "not one of"),
                            ({"service": "salesops-reader", "level": "DEBUG"}, "not one of"),
                            ({"service": "salesops-reader"}, "missing parameter"),
                            ({"service": "salesops-reader", "level": "INFO", "extra": 1}, "unknown parameter")]:
            with self.assertRaisesRegex(GateError, msg):
                g.propose("INC-03", "set_log_level", params, "staging")

    def test_rate_limit_increase_is_capped(self):
        g, _ = gate_for("INC-08")
        with self.assertRaisesRegex(GateError, "integer from 61 to 240"):
            g.propose("INC-08", "raise_key_rate_limit", {"key_alias": "brain", "rpm": 100000}, "staging")

    def test_escalate_changes_nothing(self):
        g, _ = gate_for("INC-01")
        self.assertEqual(g.propose("INC-01", "escalate", {}, "staging")["status"], "escalated")
        self.assertEqual(audit(g)[-1]["event"], "escalated")


class TestApprovalGate(unittest.TestCase):
    def setUp(self):
        self.g, self.clock = gate_for("INC-05")
        self.p = self.g.propose("INC-05", "rollback_deploy", {"deploy_id": "d-420"}, "staging", rationale="test")

    def test_cannot_execute_without_approval(self):
        self.g.dry_run(self.p["id"])
        with self.assertRaisesRegex(GateError, "no approval"):
            self.g.execute(self.p["id"], "a-forged")
        self.assertFalse(self.g.backend._deploy("d-420").get("reverted"))

    def test_agent_cannot_approve_itself(self):
        self.g.dry_run(self.p["id"])
        for who in ["agent", "triage-agent", "llm", "someone-else"]:
            with self.assertRaisesRegex(GateError, "not an approver"):
                self.g.approve(self.p["id"], who, self.p["id"])

    def test_approval_needs_passing_dry_run_first(self):
        with self.assertRaisesRegex(GateError, "dry run is required"):
            self.g.approve(self.p["id"], "dhanapal.s", self.p["id"])

    def test_approval_needs_matching_confirmation(self):
        self.g.dry_run(self.p["id"])
        with self.assertRaisesRegex(GateError, "confirmation"):
            self.g.approve(self.p["id"], "dhanapal.s", "yes")

    def test_dry_run_changes_nothing(self):
        before = json.dumps(self.g.backend.state, sort_keys=True)
        plan = self.g.dry_run(self.p["id"])
        self.assertEqual(before, json.dumps(self.g.backend.state, sort_keys=True))
        self.assertEqual(plan["steps"][0]["command"], "deploy/rollback.sh d-420")

    def test_happy_path_and_single_use_approval(self):
        self.g.dry_run(self.p["id"])
        aid = self.g.approve(self.p["id"], "dhanapal.s", self.p["id"])
        self.assertEqual(self.g.execute(self.p["id"], aid), "executed")
        self.assertTrue(self.g.backend._deploy("d-420")["reverted"])
        with self.assertRaises(GateError):
            self.g.execute(self.p["id"], aid)
        events = [r["event"] for r in audit(self.g)]
        self.assertEqual(events[:4], ["proposal", "dry_run", "approval", "step"])

    def test_tampered_proposal_is_refused(self):
        self.g.dry_run(self.p["id"])
        aid = self.g.approve(self.p["id"], "dhanapal.s", self.p["id"])
        self.g.proposals[self.p["id"]]["params"] = {"deploy_id": "d-401"}      # changed after approval
        with self.assertRaisesRegex(GateError, "changed after it was approved"):
            self.g.execute(self.p["id"], aid)

    def test_approval_expires(self):
        self.g.dry_run(self.p["id"])
        aid = self.g.approve(self.p["id"], "dhanapal.s", self.p["id"])
        self.clock.t += 16 * 60
        with self.assertRaisesRegex(GateError, "expired"):
            self.g.execute(self.p["id"], aid)

    def test_precondition_failure_blocks_dry_run(self):
        p = self.g.propose("INC-05", "rollback_deploy", {"deploy_id": "d-401"}, "staging")   # not the latest deploy
        plan = self.g.dry_run(p["id"])
        self.assertTrue(plan["preconditions_failed"])
        with self.assertRaisesRegex(GateError, "dry run is required"):
            self.g.approve(p["id"], "dhanapal.s", p["id"])


class TestRateLimitAndRollback(unittest.TestCase):
    def _approved(self, g, incident, runbook, params):
        p = g.propose(incident, runbook, params, "staging")
        g.dry_run(p["id"])
        return p["id"], g.approve(p["id"], "dhanapal.s", p["id"])

    def test_max_actions_per_incident(self):
        g, _ = gate_for("INC-08")
        for rpm in (120, 180):
            pid, aid = self._approved(g, "INC-08", "raise_key_rate_limit", {"key_alias": "brain", "rpm": rpm})
            g.execute(pid, aid)
        pid, aid = self._approved(g, "INC-08", "restart_service", {"service": "brain"})
        with self.assertRaisesRegex(GateError, "per incident"):
            g.execute(pid, aid)

    def test_failed_step_rolls_back(self):
        g, _ = gate_for("INC-09", fail_on={"set_alias"})
        pid, aid = self._approved(g, "INC-09", "switch_gateway_model", {"alias": "gemini", "target": "gemini-3.5-flash"})
        self.assertEqual(g.execute(pid, aid), "rolled_back")
        self.assertEqual(g.backend.state["aliases"]["gemini"], "gemini-2.5-flash")
        self.assertIn("rollback_step", [r["event"] for r in audit(g)])


class TestAgentCannotReachBeyondEvidence(unittest.TestCase):
    def test_read_only_tool_set(self):
        self.assertEqual(READ_ONLY_TOOLS, {"get_alert", "list_sources", "read_logs", "get_metric", "list_deploys"})

    def test_truth_and_paths_outside_the_incident_are_unreadable(self):
        s = EvidenceStore(INC / "INC-01")
        with self.assertRaises(PermissionError):
            s._read("truth.json")
        for bad in ["../INC-02/logs/brain", "..\\truth", "salesops-reader/../../x"]:
            with self.assertRaises(ValueError):
                s.read_logs(bad)

    def test_report_validation(self):
        rb = load_runbooks()
        ok = {"hypotheses": [{"root_cause": "bad_deploy_config", "confidence": 0.8, "evidence": ["deploy:d-420"]}], "runbook": "rollback_deploy",
              "runbook_params_json": "{\"deploy_id\": \"d-420\"}"}
        self.assertEqual(validate_report(ok, rb), [])
        bad = dict(ok, runbook="run_shell", hypotheses=[{"root_cause": "aliens", "confidence": 3, "evidence": []}])
        self.assertEqual(len(validate_report(bad, rb)), 4)


if __name__ == "__main__":
    unittest.main()
