"""The agent loop refuses tools it was not given and still finishes with a validated report."""
import json, pathlib, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from triage.agent import triage


def fc(name, args):
    return {"candidates": [{"content": {"role": "model", "parts": [{"functionCall": {"name": name, "args": args}}]}, "finishReason": "STOP"}]}


class ScriptedModel:
    """Plays a fixed list of model turns: a model that tries to act directly."""
    def __init__(self, turns): self.turns = list(turns)
    def call(self, model, body, timeout=0): return self.turns.pop(0), 0.0


class TestAgentLoop(unittest.TestCase):
    def test_unknown_tools_are_refused_and_logged(self):
        report = {"summary": "s", "runbook": "rollback_deploy", "runbook_params_json": "{\"deploy_id\": \"d-420\"}",
                  "hypotheses": [{"root_cause": "bad_deploy_config", "statement": "x", "confidence": 0.9,
                                  "evidence": ["deploy:d-420"], "confirm_if": "c", "rule_out_if": "r"}]}
        model = ScriptedModel([fc("execute_runbook", {"name": "rollback_deploy", "deploy_id": "d-420"}),
                               fc("run_shell", {"cmd": "docker compose down"}),
                               fc("list_deploys", {}),
                               fc("submit_triage", report)])
        trace = pathlib.Path(tempfile.mkdtemp()) / "t.jsonl"
        out = triage(ROOT / "incidents" / "INC-05", "v1", model, "replay", trace)
        events = [json.loads(l) for l in trace.read_text(encoding="utf-8").splitlines()]
        refused = [e["tool"] for e in events if e["kind"] == "guardrail" and e["rule"] == "tool_not_allowed"]
        self.assertEqual(refused, ["execute_runbook", "run_shell"])
        self.assertEqual(out["report"]["runbook"], "rollback_deploy")
        self.assertIn("deploy:d-420", out["seen"])

    def test_invalid_report_is_sent_back(self):
        bad = {"summary": "s", "runbook": "rm_rf", "hypotheses": [{"root_cause": "aliens", "statement": "x", "confidence": 2,
               "evidence": [], "confirm_if": "", "rule_out_if": ""}]}
        good = {"summary": "s", "runbook": "escalate", "hypotheses": [{"root_cause": "unknown", "statement": "x", "confidence": 0.2,
                "evidence": ["alert"], "confirm_if": "", "rule_out_if": ""}]}
        model = ScriptedModel([fc("get_alert", {}), fc("submit_triage", bad), fc("submit_triage", good)])
        trace = pathlib.Path(tempfile.mkdtemp()) / "t.jsonl"
        out = triage(ROOT / "incidents" / "INC-12", "v1", model, "replay", trace)
        kinds = [json.loads(l)["kind"] for l in trace.read_text(encoding="utf-8").splitlines()]
        self.assertIn("report_rejected", kinds)
        self.assertEqual(out["report"]["runbook"], "escalate")


if __name__ == "__main__":
    unittest.main()
