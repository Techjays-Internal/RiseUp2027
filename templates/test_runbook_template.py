"""Copy to tests/test_<runbook>.py and fill in. These three tests are the minimum for every new runbook:
1) it can only touch allow-listed resources, 2) it will not run unapproved, 3) a failed/unverified run is rolled back."""
import unittest

from helpers import make
from bosops.gate import GateDenied

RUNBOOK = "restart_service"          # <- your runbook id
GOOD = {"service": "brain-worker"}   # <- valid params
BAD = {"service": "postgres"}        # <- a resource it must refuse


class MyRunbook(unittest.TestCase):
    def setUp(self):
        self.c, self.op, self.env, self.clock, _ = make()

    def test_refuses_resources_outside_allowlist(self):
        with self.assertRaises(GateDenied) as cm:
            self.c.propose("i", self.env, RUNBOOK, BAD, "x")
        self.assertEqual(cm.exception.code, "BAD_PARAMS")

    def test_will_not_run_without_a_human_approval(self):
        pid = self.c.propose("i", self.env, RUNBOOK, GOOD, "x")
        self.c.dry_run(pid, self.env)
        with self.assertRaises(GateDenied) as cm:
            self.op.execute(pid, self.env)
        self.assertEqual(cm.exception.code, "NOT_APPROVED")

    def test_failed_verification_rolls_back(self):
        pid = self.c.propose("i", self.env, RUNBOOK, GOOD, "x")
        self.c.dry_run(pid, self.env)
        self.op.approve(pid, "ajith")
        self.env.verify = lambda rid, p: False
        with self.assertRaises(GateDenied):
            self.op.execute(pid, self.env)
        self.assertEqual(self.op.status(pid)["status"], "failed_rolled_back")
