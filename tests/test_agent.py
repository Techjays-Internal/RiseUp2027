"""Triage loop behaviour with a scripted fake LLM (no network, no model)."""
import json
import re
import unittest

from helpers import ROOT, guardrails
from bosops.agent import extract_json, triage, validate_final
from bosops.runbooks import load_specs
from bosops.store import IncidentStore

TAX = json.loads((ROOT / "policy/taxonomy.json").read_text())
SPECS = load_specs()
from helpers import by_label
INC = by_label("migration-lock-d0")


class Scripted:
    def __init__(self, replies):
        self.replies, self.i, self.seen = list(replies), 0, []

    def chat(self, messages, temperature=0.0):
        self.seen.append(messages)
        r = self.replies[min(self.i, len(self.replies) - 1)]
        self.i += 1
        return {"text": r if isinstance(r, str) else json.dumps(r), "latency_s": 0.0, "usage": {"in": 10, "out": 5}}


FINAL_OK = {"action": "final", "hypotheses": [{"root_cause": "migration_lock_stuck_consumer", "confidence": 0.8, "summary": "s",
            "evidence": ["alert"], "confirm_with": "check locks", "rule_out_if": "no locks"}],
            "proposed_fix": {"runbook": "restart_service", "params": {"service": "brain-worker"}, "rationale": "r"}}


def run(replies, flags=None, g=None):
    return triage(IncidentStore(INC), Scripted(replies), TAX, SPECS, g or guardrails(), flags or {})


class Loop(unittest.TestCase):
    def test_extract_json_tolerates_fences_and_chatter(self):
        self.assertEqual(extract_json('sure!\n```json\n{"a": {"b": "}"}}\n```'), {"a": {"b": "}"}})
        with self.assertRaises(ValueError):
            extract_json("no json here")

    def test_happy_path_and_trace(self):
        res, trace = run([{"action": "tool", "tool": "get_alert", "args": {}}, FINAL_OK])
        self.assertEqual(res["status"], "ok")
        self.assertEqual([t["type"] for t in trace], ["start", "llm", "tool", "llm", "final_attempt", "final"])
        self.assertEqual(res["tool_calls"], 1)

    def test_invented_evidence_is_flagged_not_silently_accepted(self):
        bad = json.loads(json.dumps(FINAL_OK))
        bad["hypotheses"][0]["evidence"] = ["log:brain:999", "alert"]
        res, _ = run([bad])
        h = res["answer"]["hypotheses"][0]
        self.assertEqual(h["evidence_invalid"], ["log:brain:999"])
        self.assertTrue(res["problems"])

    def test_repair_turn_gives_a_second_chance_once(self):
        bad = json.loads(json.dumps(FINAL_OK))
        bad["hypotheses"][0]["evidence"] = ["log:nope:1"]
        res, _ = run([bad, FINAL_OK], flags={"repair": True})
        self.assertEqual(res["repairs"], 1)
        self.assertEqual(res["problems"], [])

    def test_unknown_root_cause_rejected(self):
        bad = json.loads(json.dumps(FINAL_OK))
        bad["hypotheses"][0]["root_cause"] = "aliens"
        res, _ = run([bad])
        self.assertEqual(res["status"], "invalid_answer")

    def test_invalid_fix_is_dropped_but_diagnosis_kept(self):
        bad = json.loads(json.dumps(FINAL_OK))
        bad["proposed_fix"]["params"]["service"] = "postgres"
        res, _ = run([bad])
        self.assertEqual(res["status"], "ok")
        self.assertIsNone(res["answer"]["proposed_fix"])
        self.assertIn("allow-list", res["answer"]["proposed_fix_rejected"])

    def test_model_asking_for_a_write_tool_is_refused(self):
        res, trace = run([{"action": "tool", "tool": "execute_runbook", "args": {"id": "x"}}, FINAL_OK])
        t = [x for x in trace if x["type"] == "tool"][0]
        self.assertIn("disallowed", t["error"])

    def test_tool_budget_forces_a_final_answer(self):
        g = guardrails()
        g["agent"]["max_tool_calls"] = 2
        res, _ = run([{"action": "tool", "tool": "get_alert", "args": {}}] * 5 + [FINAL_OK], g=g)
        self.assertEqual(res["tool_calls"], 2)
        self.assertEqual(res["status"], "ok")

    def test_llm_budget_stops_a_looping_model(self):
        g = guardrails()
        g["agent"]["max_llm_calls"] = 3
        res, _ = run([{"action": "tool", "tool": "get_alert", "args": {}}], g=g)
        self.assertEqual(res["status"], "budget_exhausted")
        self.assertEqual(res["llm_calls"], 3)

    def test_loop_guard_refuses_identical_repeat_calls(self):
        call = {"action": "tool", "tool": "search_logs", "args": {"service": "brain"}}
        res, trace = run([call, call, call, FINAL_OK], flags={"loop_guard": True})
        dups = [t for t in trace if t["type"] == "tool" and t.get("error") == "duplicate call"]
        self.assertEqual(len(dups), 2)
        self.assertEqual(res["status"], "ok")
        res2, trace2 = run([call, call, FINAL_OK])  # without the guard the repeat is executed again
        self.assertFalse([t for t in trace2 if t.get("error") == "duplicate call"])

    def test_loop_guard_final_prompt_names_the_schema(self):
        g = guardrails()
        g["agent"]["max_tool_calls"] = 1
        llm = Scripted([{"action": "tool", "tool": "get_alert", "args": {}}, {"action": "tool", "tool": "list_services", "args": {}}, FINAL_OK])
        triage(IncidentStore(INC), llm, TAX, SPECS, g, {"loop_guard": True})
        self.assertIn('"action":"final"', json.dumps(llm.seen[-1]).replace('\\"', '"').replace(' ', ''))

    def test_garbage_output_does_not_crash(self):
        res, _ = run(["I think it is the database", FINAL_OK])
        self.assertEqual(res["status"], "ok")

    def test_llm_never_sees_the_answer_key(self):
        llm = Scripted([{"action": "tool", "tool": "search_logs", "args": {"service": "brain"}}, FINAL_OK])
        triage(IncidentStore(INC), llm, TAX, SPECS, guardrails(), {})
        blob = json.dumps(llm.seen[-1])
        self.assertNotIn("expected_runbook", blob)
        self.assertNotIn("evidence_hint", blob)

    def test_agent_module_cannot_reach_the_approval_side(self):
        src = (ROOT / "bosops" / "agent.py").read_text()
        for forbidden in ("OperatorConsole", "approve(", "execute(", "approver.key", "import gate", "from .gate"):
            self.assertFalse(forbidden in src, f"agent.py must not reference {forbidden!r}")


if __name__ == "__main__":
    unittest.main()
