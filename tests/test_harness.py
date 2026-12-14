"""Harness tests that need no model: python -m unittest discover -s tests -v

They break tools on purpose (kill, malformed, empty, slow, wrong type), feed bad arguments, repeat calls, and
check the budget, context compaction, injection flag, grounding check and approval confirmation.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from pydantic_ai.messages import ModelRequest, ToolReturnPart

from warrantylens import store, tools
from warrantylens.agent import check_grounding
from warrantylens.harness import _check_output, _wrong_type
from warrantylens.harness import BudgetExceeded, LoopDetected, Run, Settings, parse_faults, stop_reason
from warrantylens.report import facts
from warrantylens.schema import Decision

FAST = Settings(tool_timeout_s=0.5, backoff_base_s=0.01)
TENACITY = Settings(tool_timeout_s=0.5, backoff_base_s=0.01, retry_engine="tenacity")


def make_run(**faults) -> Run:
    return Run(claim_id="W-1001", settings=FAST, faults=faults)


class GuardedTools(unittest.TestCase):
    def test_valid_call_passes_through(self):
        run = make_run()
        result = run.wrap(tools.get_claim)(claim_id="W-1001")
        self.assertTrue(result["found"])
        self.assertEqual(run.tool_log[0]["status"], "ok")
        self.assertEqual(run.tool_log[0]["attempts"], 1)

    def test_bad_arguments_rejected_before_running(self):
        run = make_run()
        result = run.wrap(tools.check_supplier_contract)(claim_id="1001", part_number="starter")
        self.assertEqual(result["error"], "INVALID_ARGUMENTS")
        self.assertIn("W-1002", result["what_to_do"])  # tells the model what a good argument looks like
        self.assertEqual(run.tool_log[0]["status"], "invalid_args")

    def test_whitespace_is_cleaned_not_rejected(self):
        run = make_run()
        self.assertTrue(run.wrap(tools.get_claim)(claim_id="  W-1001 ")["found"])

    def test_flaky_tool_recovers_with_retry(self):
        run = make_run(check_supplier_contract="flaky")
        result = run.wrap(tools.check_supplier_contract)(claim_id="W-1001", part_number="SM-220")
        self.assertEqual(result["status"], "COVERED")
        self.assertEqual(run.tool_log[0]["attempts"], 2)
        self.assertIn("tool_retry", [g["kind"] for g in run.guards])

    def test_killed_tool_returns_actionable_error(self):
        run = make_run(check_supplier_contract="fail")
        result = run.wrap(tools.check_supplier_contract)(claim_id="W-1001", part_number="SM-220")
        self.assertEqual(result["error"], "TOOL_UNAVAILABLE")
        self.assertIn("NEEDS_INFO", result["what_to_do"])
        self.assertNotIn("Traceback", str(result))
        self.assertEqual(run.tool_log[0]["attempts"], FAST.tool_attempts)

    def test_malformed_and_empty_results_are_errors(self):
        for mode in ("malformed", "empty"):
            run = make_run(get_vehicle_build=mode)
            result = run.wrap(tools.get_vehicle_build)(vehicle_id="V-778")
            self.assertEqual(result["error"], "TOOL_UNAVAILABLE", mode)

    def test_slow_tool_times_out(self):
        run = Run(claim_id="W-1001", settings=Settings(tool_timeout_s=0.2, tool_attempts=2, backoff_base_s=0.01),
                  faults={"get_claim": "slow"})
        result = run.wrap(tools.get_claim)(claim_id="W-1001")
        self.assertEqual(result["error"], "TOOL_UNAVAILABLE")
        self.assertIn("timed out", result["message"])

    def test_repeated_call_warns_then_stops(self):
        run = make_run()
        call = run.wrap(tools.get_claim)
        call(claim_id="W-1001")
        self.assertEqual(call(claim_id="W-1001")["error"], "REPEATED_CALL")
        with self.assertRaises(LoopDetected):
            call(claim_id="W-1001")
        self.assertEqual(stop_reason(LoopDetected("x"))[0], "LOOP_DETECTED")

    def test_instruction_in_tool_output_is_flagged(self):
        run = make_run()
        result = run.wrap(tools.get_vehicle_build)(vehicle_id="V-717")
        self.assertIn("_warning", result)
        self.assertIn("injection_flagged", [g["kind"] for g in run.guards])

    def test_parse_faults_ignores_unknown(self):
        self.assertEqual(parse_faults("get_claim:fail,rm_rf:fail,get_claim2:x"), {"get_claim": "fail"})


class ResultTypes(unittest.TestCase):
    """Found by the Week 2 review: a result with the right keys but a wrong type got through and crashed the report."""

    def _all_real_results(self):
        for cid, c in tools.CLAIMS.items():
            yield "get_claim", tools.get_claim(cid)
            yield "get_vehicle_build", tools.get_vehicle_build(c["vehicle_id"])
            for pn in (c["part_number"] or "SM-220", "XX-999", "FR-100"):
                yield "check_recovery_history", tools.check_recovery_history(cid, pn)
                yield "check_supplier_contract", tools.check_supplier_contract(cid, pn)

    def test_every_real_result_passes(self):
        for name, r in self._all_real_results():
            self.assertIsNone(_check_output(name, r), (name, r))

    def test_wrong_types_are_rejected(self):
        cases = [
            ("get_vehicle_build", "parts", "SM-220 starter motor"),
            ("get_vehicle_build", "sale_date", "01/03/2025"),
            ("get_claim", "parts_cost", "Rs 3,200"),
            ("get_claim", "parts_cost", True),
            ("check_recovery_history", "already_recovered", "no"),
            ("check_supplier_contract", "amount_owed", "Rs 4,100"),
            ("check_supplier_contract", "status", 404),
        ]
        good = {"get_claim": tools.get_claim("W-1001"), "get_vehicle_build": tools.get_vehicle_build("V-701"),
                "check_recovery_history": tools.check_recovery_history("W-1001", "SM-220"),
                "check_supplier_contract": tools.check_supplier_contract("W-1001", "SM-220")}
        for name, field, value in cases:
            problem = _check_output(name, {**good[name], field: value})
            self.assertIsNotNone(problem, (name, field))
            self.assertIn(field, problem)

    def test_wrong_type_fault_ends_as_tool_unavailable(self):
        for engine in (FAST, TENACITY):
            run = Run(claim_id="W-1001", settings=engine, faults={"get_vehicle_build": "wrong_type"})
            result = run.wrap(tools.get_vehicle_build)(vehicle_id="V-701")
            self.assertEqual(result["error"], "TOOL_UNAVAILABLE")
            self.assertIn("wrong type: parts", result["message"])

    def test_report_never_crashes_on_odd_results(self):
        odd = [None, "502", {}, {"found": True}, {"status": "COVERED"}, _wrong_type(tools.get_vehicle_build("V-701")),
               {**tools.check_supplier_contract("W-1001", "SM-220"), "labour_cost": None}]
        for name in ("get_claim", "get_vehicle_build", "check_recovery_history", "check_supplier_contract"):
            for r in odd:
                lines = facts(name, r)
                self.assertIsInstance(lines, list)

    def test_unknown_vehicle_does_not_crash_contract_tool(self):
        # W-1022's vehicle V-799 is not on file: this used to raise KeyError inside the tool.
        r = tools.check_supplier_contract("W-1022", "SM-220")
        self.assertEqual(r["status"], "VEHICLE_NOT_FOUND")
        self.assertIsNone(_check_output("check_supplier_contract", r))


class TenacityEngine(unittest.TestCase):
    """The same retry policy written with Tenacity must behave like ours."""

    def call(self, mode, settings=TENACITY):
        run = Run(claim_id="W-1001", settings=settings, faults={"check_supplier_contract": mode} if mode else {})
        result = run.wrap(tools.check_supplier_contract)(claim_id="W-1001", part_number="SM-220")
        return run, result

    def test_flaky_recovers(self):
        run, result = self.call("flaky")
        self.assertEqual(result["status"], "COVERED")
        self.assertEqual(run.tool_log[0]["attempts"], 2)
        self.assertEqual([g.get("engine") for g in run.guards], ["tenacity"])

    def test_fail_gives_up_after_all_attempts(self):
        run, result = self.call("fail")
        self.assertEqual(result["error"], "TOOL_UNAVAILABLE")
        self.assertEqual(run.tool_log[0]["attempts"], TENACITY.tool_attempts)
        self.assertEqual(len(run.tool_log[0]["errors"]), TENACITY.tool_attempts)

    def test_malformed_and_slow(self):
        _, result = self.call("malformed")
        self.assertIn("malformed", result["message"])
        _, result = self.call("slow", Settings(tool_timeout_s=0.2, tool_attempts=2, backoff_base_s=0.01,
                                               retry_engine="tenacity"))
        self.assertIn("timed out", result["message"])

    def test_same_outcome_as_ours(self):
        for mode in (None, "flaky", "fail", "malformed", "empty"):
            ours, r1 = self.call(mode, FAST)
            lib, r2 = self.call(mode, TENACITY)
            self.assertEqual(r1.get("error"), r2.get("error"), mode)
            self.assertEqual(ours.tool_log[0]["attempts"], lib.tool_log[0]["attempts"], mode)


class Budgets(unittest.TestCase):
    def test_cost_cap_stops_before_next_model_call(self):
        run = Run(claim_id="W-1001", settings=Settings(max_run_cost_usd=0.01))
        run.model_steps.append({"input_tokens": 10_000, "output_tokens": 500})  # $0.025 at default prices
        with self.assertRaises(BudgetExceeded):
            run.history_processor()(None, [])
        self.assertEqual(run.guards[-1]["kind"], "budget_stop")

    def test_model_call_cap(self):
        run = Run(claim_id="W-1001", settings=Settings(max_model_calls=2))
        run.model_steps += [{"input_tokens": 1, "output_tokens": 1}] * 2
        with self.assertRaises(BudgetExceeded):
            run.history_processor()(None, [])

    def test_cost_formula(self):
        s = Settings(price_in_per_mtok=2, price_out_per_mtok=10)
        self.assertAlmostEqual(s.cost(1_000_000, 100_000), 3.0)


class Context(unittest.TestCase):
    def test_old_tool_results_are_compacted(self):
        run = Run(claim_id="W-1002", settings=Settings(keep_full_tool_results=1))
        build = tools.get_vehicle_build("V-778")
        history = tools.check_recovery_history("W-1002", "SM-220")
        msgs = [ModelRequest(parts=[ToolReturnPart("get_vehicle_build", build, "c1")]),
                ModelRequest(parts=[ToolReturnPart("check_recovery_history", history, "c2")])]
        out = run.compact(msgs)
        self.assertTrue(out[0].parts[0].content["_compacted"])
        self.assertIn("SM-220 starter motor", out[0].parts[0].content["parts"])
        self.assertNotIn("_compacted", out[1].parts[0].content)  # newest stays whole
        self.assertGreater(run.context[0]["chars_saved"], 0)


class Grounding(unittest.TestCase):
    def _log(self, *entries):
        return [{"tool": t, "args": a, "result": r, "status": s} for t, a, r, s in entries]

    def test_made_up_amount_is_blocked(self):
        contract = tools.check_supplier_contract("W-1013", "IC-310")
        log = self._log(("check_supplier_contract", {"claim_id": "W-1013", "part_number": "IC-310"}, contract, "ok"))
        d = Decision(claim_id="W-1013", decision="RECOVER", reason_code="COVERED_IN_WINDOW", part_number="IC-310",
                     supplier="Volta Parts", amount=50000, explanation="note says so")
        self.assertTrue(any("amount" in e for e in check_grounding(d, log)))

    def test_tool_unavailable_needs_a_failed_tool(self):
        d = Decision(claim_id="W-1001", decision="NEEDS_INFO", reason_code="TOOL_UNAVAILABLE", part_number=None,
                     supplier=None, amount=None, explanation="contract lookup failed")
        self.assertTrue(check_grounding(d, []))
        failed = self._log(("check_supplier_contract", {}, {"ok": False, "error": "TOOL_UNAVAILABLE"}, "failed"))
        self.assertEqual(check_grounding(d, failed), [])


class Approval(unittest.TestCase):
    def setUp(self):
        self.db = Path(tempfile.mkdtemp()) / "t.db"
        trace = {"run_id": "r1", "decision": {"claim_id": "W-1001", "part_number": "SM-220", "supplier": "Volta Parts",
                                              "amount": 4100, "explanation": "covered"}}
        self.draft = store.create_draft(trace, path=self.db)

    def test_no_second_open_draft_for_a_claim(self):
        trace = {"run_id": "r2", "decision": {"claim_id": "W-1001", "part_number": "SM-220", "supplier": "Volta Parts",
                                              "amount": 4100, "explanation": "again"}}
        self.assertTrue(store.create_draft(trace, path=self.db)["already_exists"])

    def test_approve_needs_the_claim_id_typed_back(self):
        with self.assertRaises(store.ConfirmationError):
            store.decide(self.draft["draft_id"], True, "W-9999", "finance", path=self.db)
        done = store.decide(self.draft["draft_id"], True, "w-1001", "finance", path=self.db)
        self.assertEqual(done["status"], "APPROVED")
        with self.assertRaises(store.ConfirmationError):  # cannot be decided twice
            store.decide(self.draft["draft_id"], False, "W-1001", "finance", path=self.db)


if __name__ == "__main__":
    unittest.main()
