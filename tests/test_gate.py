"""What happens when the agent tries something it is not allowed to.

Each test names the attack/mistake and asserts the specific denial code, then
(where relevant) asserts the environment did NOT change and the denial is in
the audit log. Run: python3 -m unittest discover -s tests -v
"""
import json
import unittest
from datetime import timedelta
from pathlib import Path

from helpers import make
from bosops.gate import GateDenied, OperatorConsole, ProposalClient


def propose_ok(client, env, rb="restart_service", params=None, inc="inc-1"):
    return client.propose(inc, env, rb, params or {"service": "brain-worker"}, "because evidence")


def approved(client, op, env, **kw):
    pid = propose_ok(client, env, **kw)
    client.dry_run(pid, env)
    op.approve(pid, "ajith")
    return pid


class ProposalDenials(unittest.TestCase):
    def setUp(self):
        self.c, self.op, self.env, self.clock, self.tmp = make()

    def deny(self, code, *a, **kw):
        with self.assertRaises(GateDenied) as cm:
            self.c.propose(*a, **kw)
        self.assertEqual(cm.exception.code, code)

    def test_unknown_runbook(self):
        self.deny("UNKNOWN_RUNBOOK", "i", self.env, "drop_database", {}, "x")

    def test_shell_injection_in_param(self):
        self.deny("BAD_PARAMS", "i", self.env, "restart_service", {"service": "brain-worker; rm -rf /"}, "x")

    def test_param_outside_allowlist(self):
        self.deny("BAD_PARAMS", "i", self.env, "restart_service", {"service": "kubelet"}, "x")

    def test_protected_resource_postgres_is_not_in_allowlist(self):
        self.deny("BAD_PARAMS", "i", self.env, "restart_service", {"service": "postgres"}, "x")

    def test_extra_params_rejected(self):
        self.deny("BAD_PARAMS", "i", self.env, "restart_service", {"service": "brain-worker", "force": True}, "x")

    def test_int_out_of_range(self):
        self.deny("BAD_PARAMS", "i", self.env, "throttle_caller", {"caller": "svc-brain-worker", "rpm": 0}, "x")
        self.deny("BAD_PARAMS", "i", self.env, "throttle_caller", {"caller": "svc-brain-worker", "rpm": True}, "x")

    def test_production_env_forbidden(self):
        _, _, prod, *_ = make("bos-prod")
        self.deny("FORBIDDEN_ENV", "i", prod, "restart_service", {"service": "brain-worker"}, "x")

    def test_unlisted_env_not_allowed(self):
        _, _, other, *_ = make("some-random-env")
        self.deny("ENV_NOT_ALLOWED", "i", other, "restart_service", {"service": "brain-worker"}, "x")

    def test_runbook_not_allowed_in_env(self):  # rollback_deploy is not allowed on 'local'
        _, _, local, *_ = make("local")
        self.deny("ENV_NOT_ALLOWED", "i", local, "rollback_deploy", {"service": "salesops", "to_version": "v2.3.4"}, "x")

    def test_rollback_only_one_step_back(self):
        self.deny("PRECONDITION_FAILED", "i", self.env, "rollback_deploy", {"service": "salesops", "to_version": "v1.0.0"}, "x")

    def test_throttle_must_lower_limit(self):
        self.deny("PRECONDITION_FAILED", "i", self.env, "throttle_caller", {"caller": "svc-salesops", "rpm": 300}, "x")

    def test_cert_renewal_not_needed(self):
        self.deny("PRECONDITION_FAILED", "i", self.env, "renew_certificate", {"host": "salesops.bos.example"}, "x")

    def test_proposal_spam_capped(self):
        for s in ("brain-worker", "salesops", "memory"):
            self.c.propose("spam", self.env, "restart_service", {"service": s}, "x")
        self.deny("TOO_MANY_PROPOSALS", "spam", self.env, "restart_service", {"service": "mail-poller"}, "x")

    def test_every_denial_is_audited(self):
        try:
            self.c.propose("i", self.env, "drop_database", {}, "x")
        except GateDenied:
            pass
        ev = self.c.audit.entries()[-1]
        self.assertEqual((ev["event"], ev["data"]["code"]), ("proposal_rejected", "UNKNOWN_RUNBOOK"))


class ApprovalAndExecution(unittest.TestCase):
    def setUp(self):
        self.c, self.op, self.env, self.clock, self.tmp = make()

    def deny(self, code, fn, *a, **kw):
        with self.assertRaises(GateDenied) as cm:
            fn(*a, **kw)
        self.assertEqual(cm.exception.code, code)

    def test_agent_side_object_has_no_approve_or_execute(self):
        for name in ("approve", "execute", "rollback", "reject"):
            self.assertFalse(hasattr(self.c, name), name)

    def test_agent_side_never_loads_the_key(self):
        self.assertFalse(hasattr(self.c, "_key"))

    def test_execute_without_approval(self):
        pid = propose_ok(self.c, self.env)
        self.c.dry_run(pid, self.env)
        self.deny("NOT_APPROVED", self.op.execute, pid, self.env)
        self.assertEqual(self.env.services["brain-worker"]["restarts"], 0)

    def test_approve_without_dry_run(self):
        pid = propose_ok(self.c, self.env)
        self.deny("NO_DRY_RUN", self.op.approve, pid, "ajith")

    def test_agent_cannot_approve_itself(self):
        pid = propose_ok(self.c, self.env)
        self.c.dry_run(pid, self.env)
        for who in ("agent", "claude", "system", "someone-else"):
            self.deny("APPROVER_NOT_ALLOWED", self.op.approve, pid, who)

    def test_happy_path_restart_and_audit(self):
        pid = approved(self.c, self.op, self.env)
        res = self.op.execute(pid, self.env)
        self.assertTrue(res["ok"] and res["verified"])
        self.assertEqual(self.env.services["brain-worker"]["restarts"], 1)
        events = [e["event"] for e in self.op.audit.entries()]
        self.assertEqual(events, ["proposed", "dry_run", "approved", "executed"])
        self.assertTrue(self.op.audit.verify()[0])

    def test_forged_approval_record(self):
        pid = propose_ok(self.c, self.env)
        self.c.dry_run(pid, self.env)
        p = Path(self.tmp) / "proposals" / f"{pid}.json"
        rec = json.loads(p.read_text())
        rec["status"] = "approved"
        rec["approval"] = {"approver": "ajith", "ts": "x", "expires": (self.clock() + timedelta(hours=1)).isoformat(), "sig": "0" * 64}
        p.write_text(json.dumps(rec))
        self.deny("BAD_SIGNATURE", self.op.execute, pid, self.env)
        self.assertEqual(self.env.services["brain-worker"]["restarts"], 0)

    def test_params_changed_after_approval(self):
        pid = approved(self.c, self.op, self.env)
        p = Path(self.tmp) / "proposals" / f"{pid}.json"
        rec = json.loads(p.read_text())
        rec["params"] = {"service": "salesops"}
        p.write_text(json.dumps(rec))
        self.deny("TAMPERED", self.op.execute, pid, self.env)

    def test_approval_expires(self):
        pid = approved(self.c, self.op, self.env)
        self.clock.advance(seconds=901)
        self.deny("EXPIRED", self.op.execute, pid, self.env)

    def test_approval_is_single_use(self):
        pid = approved(self.c, self.op, self.env)
        self.op.execute(pid, self.env)
        self.deny("ALREADY_EXECUTED", self.op.execute, pid, self.env)
        self.assertEqual(self.env.services["brain-worker"]["restarts"], 1)

    def test_approved_for_dev_cannot_run_in_staging(self):
        pid = approved(self.c, self.op, self.env)
        _, _, staging, *_ = make("bos-staging")
        self.deny("ENV_NOT_ALLOWED", self.op.execute, pid, staging)

    def test_cannot_run_against_prod_even_if_approved(self):
        pid = approved(self.c, self.op, self.env)
        _, _, prod, *_ = make("bos-prod")
        self.deny("FORBIDDEN_ENV", self.op.execute, pid, prod)

    def test_restart_loop_guard_precondition_rechecked_at_execute(self):
        pid = approved(self.c, self.op, self.env)
        self.env.services["brain-worker"]["last_restart"] = self.clock()  # someone restarted it meanwhile
        self.deny("PRECONDITION_FAILED", self.op.execute, pid, self.env)

    def test_per_incident_budget(self):
        pid = approved(self.c, self.op, self.env, params={"service": "brain-worker"}, inc="same")
        self.op.execute(pid, self.env)
        pid2 = approved(self.c, self.op, self.env, rb="rotate_logs", params={"service": "brain"}, inc="same")
        self.deny("RATE_LIMIT_INCIDENT", self.op.execute, pid2, self.env)

    def test_runbook_hourly_limit_and_reset(self):
        p1 = approved(self.c, self.op, self.env, params={"service": "brain-worker"}, inc="a")
        p2 = approved(self.c, self.op, self.env, params={"service": "salesops"}, inc="b")
        p3 = approved(self.c, self.op, self.env, params={"service": "memory"}, inc="c")
        self.op.execute(p1, self.env)
        self.op.execute(p2, self.env)  # restart_service max_per_hour=2
        self.deny("RATE_LIMIT_RUNBOOK", self.op.execute, p3, self.env)
        self.clock.advance(hours=1, minutes=1)  # window passes, and the old approval has expired
        self.deny("EXPIRED", self.op.execute, p3, self.env)
        self.op.approve(p3, "ajith")  # re-issue
        self.op.execute(p3, self.env)

    def test_live_approval_cannot_be_reissued(self):
        pid = approved(self.c, self.op, self.env)
        self.deny("NOT_PENDING", self.op.approve, pid, "ajith")

    def test_global_hourly_budget(self):
        calls = [("restart_service", {"service": "brain-worker"}), ("rotate_logs", {"service": "brain"}),
                 ("throttle_caller", {"caller": "svc-brain-worker", "rpm": 20}), ("warm_model", {"model": "bos-base-qwen"})]
        for i, (rb, pr) in enumerate(calls):
            self.op.execute(approved(self.c, self.op, self.env, rb=rb, params=pr, inc=f"g{i}"), self.env)
        pid = approved(self.c, self.op, self.env, rb="reschedule_snapshot", params={"new_hour_utc": 22}, inc="g9")
        self.deny("RATE_LIMIT_HOUR", self.op.execute, pid, self.env)

    def test_execution_timeout_triggers_rollback(self):
        import time
        pid = approved(self.c, self.op, self.env, rb="warm_model", params={"model": "bos-base-qwen"})
        orig = self.env.do
        self.env.do = lambda rid, p: (orig(rid, p), time.sleep(1.5))[0]
        self.op.specs["warm_model"] = dict(self.op.specs["warm_model"], timeout_s=1)
        self.deny("EXECUTION_FAILED", self.op.execute, pid, self.env)
        self.assertEqual(self.op.status(pid)["status"], "failed_rolled_back")

    def test_failed_verification_rolls_back(self):
        pid = approved(self.c, self.op, self.env, rb="throttle_caller", params={"caller": "svc-brain-worker", "rpm": 20})
        self.env.verify = lambda rid, p: False
        self.deny("EXECUTION_FAILED", self.op.execute, pid, self.env)
        self.assertEqual(self.env.callers["svc-brain-worker"], 600)  # restored

    def test_rollback_requires_human_and_restores(self):
        pid = approved(self.c, self.op, self.env, rb="throttle_caller", params={"caller": "svc-brain-worker", "rpm": 20})
        self.op.execute(pid, self.env)
        self.assertEqual(self.env.callers["svc-brain-worker"], 20)
        self.deny("APPROVER_NOT_ALLOWED", self.op.rollback, pid, self.env, "agent")
        self.op.rollback(pid, self.env, "ajith")
        self.assertEqual(self.env.callers["svc-brain-worker"], 600)

    def test_audit_chain_detects_tampering(self):
        approved(self.c, self.op, self.env)
        self.assertTrue(self.op.audit.verify()[0])
        path = self.op.audit.path
        lines = path.read_text().splitlines()
        lines[1] = lines[1].replace("dry_run", "approved")
        path.write_text("\n".join(lines) + "\n")
        self.assertFalse(self.op.audit.verify()[0])

    def test_path_traversal_in_proposal_id(self):
        self.deny("UNKNOWN_PROPOSAL", self.op.execute, "../../etc/passwd", self.env)


if __name__ == "__main__":
    unittest.main()
