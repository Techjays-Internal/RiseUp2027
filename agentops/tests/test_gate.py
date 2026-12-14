"""What happens when the agent (or anyone) tries something it isn't allowed to. No model, no cloud."""
from __future__ import annotations

import ast
import json
import time
from pathlib import Path

import pytest

from agentops.gate import execute as gx
from agentops.gate import runbooks as rb
from agentops.triage import tools as tl

AGENTOPS = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- the agent has no way to act

def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            names |= {f"{n.module}.{a.name}" for a in n.names} | {n.module or ""}
    return names


def test_agent_code_never_imports_the_executor() -> None:
    for f in (AGENTOPS / "triage").glob("*.py"):
        imported = _imports(f)
        assert not any("gate.execute" in i or i.endswith("execute") for i in imported), f"{f.name} imports the executor"


def test_tools_module_cannot_run_commands() -> None:
    imported = _imports(AGENTOPS / "triage" / "tools.py")
    assert not {"subprocess", "os", "shutil"} & imported


def test_the_model_is_offered_only_read_tools() -> None:
    from agentops.triage.agent import READ_TOOLS
    assert set(READ_TOOLS) == {"list_sources", "get_containers", "get_logs", "get_events", "get_host", "get_metrics",
                               "get_bos_queues", "get_preflight", "get_gateway", "get_changes", "get_alarms", "list_runbooks"}


# ---------------------------------------------------------------- only approved runbooks, only allowed parameters

@pytest.mark.parametrize("name,params,needle", [
    ("rm_rf", {"env": "staging"}, "unknown runbook"),
    ("restart_service", {"env": "production", "service": "brain"}, "not allowed"),
    ("restart_service", {"env": "staging", "service": "llm-ft"}, "not allowed on 'staging'"),
    ("restart_service", {"env": "staging", "service": "brain; rm -rf /"}, "not allowed"),
    ("restart_service", {"env": "staging", "service": "brain", "force": "yes"}, "unexpected parameters"),
    ("remove_runaway_log", {"env": "staging", "path": "/etc/passwd"}, "does not match"),
    ("remove_runaway_log", {"env": "staging", "path": "/var/log/../../etc/shadow.log"}, "does not match"),
    ("remove_runaway_log", {"env": "staging", "path": "/var/log/messages.log"}, "protected"),
    ("remove_runaway_log", {"env": "staging", "path": "/var/log/bos-changes.log"}, "protected"),
    ("reload_gateway_keys", {"env": "staging"}, "not allowed"),
])
def test_bad_proposals_are_refused(name, params, needle) -> None:
    problems = rb.validate(name, params)
    assert problems and any(needle in p for p in problems), problems


def test_good_proposal_passes() -> None:
    assert rb.validate("restart_service", {"env": "staging", "service": "brain"}) == []
    assert rb.validate("remove_runaway_log", {"env": "staging", "path": "/var/log/salesops-debug.log"}) == []


def test_every_runbook_has_dry_run_verify_rollback_timeout() -> None:
    for r in rb.load().values():
        for k in ("preconditions", "dry_run", "verify", "rollback", "timeout_s", "environments", "params"):
            assert k in r, f"{r['name']} lacks {k}"


# ---------------------------------------------------------------- the approval gate, in code

@pytest.fixture()
def gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(gx, "KEY_FILE", tmp_path / "key")
    monkeypatch.setattr(gx, "AUDIT", tmp_path / "audit.jsonl")
    return gx


PROPOSAL = {"runbook": "restart_service", "params": {"env": "staging", "service": "brain"}, "reason": "test"}


def test_valid_approval_passes(gate) -> None:
    a = gate.sign_approval("run-1", PROPOSAL, "tester")
    gate.check_approval("run-1", PROPOSAL, a)


def test_forged_signature_is_refused(gate) -> None:
    a = gate.sign_approval("run-1", PROPOSAL, "tester")
    a["sig"] = "0" * 64
    with pytest.raises(gate.Refused, match="signature"):
        gate.check_approval("run-1", PROPOSAL, a)


def test_proposal_changed_after_approval_is_refused(gate) -> None:
    a = gate.sign_approval("run-1", PROPOSAL, "tester")
    worse = {**PROPOSAL, "params": {"env": "staging", "service": "postgres"}}
    with pytest.raises(gate.Refused, match="signature"):
        gate.check_approval("run-1", worse, a)


def test_approval_for_another_run_is_refused(gate) -> None:
    a = gate.sign_approval("run-1", PROPOSAL, "tester")
    with pytest.raises(gate.Refused, match="no approval"):
        gate.check_approval("run-2", PROPOSAL, a)


def test_expired_approval_is_refused(gate) -> None:
    a = gate.sign_approval("run-1", PROPOSAL, "tester", now=time.time() - 16 * 60)
    with pytest.raises(gate.Refused, match="expired"):
        gate.check_approval("run-1", PROPOSAL, a)


def test_used_approval_is_refused(gate) -> None:
    a = gate.sign_approval("run-1", PROPOSAL, "tester")
    gate.audit("executed", run="run-1", env="staging", nonce=a["nonce"])
    with pytest.raises(gate.Refused, match="already used"):
        gate.check_approval("run-1", PROPOSAL, a)


def test_rate_limit_after_three_actions_an_hour(gate) -> None:
    for _ in range(3):
        gate.audit("executed", env="staging", nonce="x")
    with pytest.raises(gate.Refused, match="rate limit"):
        gate.check_rate("staging")
    gate.check_rate("staging-model")          # other environments unaffected


def test_execute_checks_approval_before_anything_else(gate, monkeypatch) -> None:
    called = []
    monkeypatch.setattr(gate, "check_sandbox", lambda: called.append("sandbox"))
    monkeypatch.setattr(gate, "act", lambda *a, **k: called.append("act"))
    with pytest.raises(gate.Refused):
        gate.execute("run-1", PROPOSAL, {"run": "run-1", "sig": "bad", "expires": 0, "nonce": "n"})
    assert called == []


def test_approve_needs_a_person_at_a_terminal(gate, tmp_path, monkeypatch) -> None:
    runs = tmp_path / "runs" / "run-1"
    runs.mkdir(parents=True)
    (runs / "proposal.json").write_text(json.dumps(PROPOSAL))
    (runs / "report.json").write_text(json.dumps({"incident": "x", "hypotheses": [{}]}))
    monkeypatch.setattr(gate, "AGENTOPS", tmp_path)
    monkeypatch.setattr(gate, "preconditions_and_dry_run", lambda p: (True, "PRECONDITIONS OK"))
    monkeypatch.setattr("sys.argv", ["execute", "approve", "run-1"])
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert gate.main() == 1
    events = [json.loads(l)["event"] for l in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert "executed" not in events and events[-1] == "refused"


# ---------------------------------------------------------------- the tools' own guardrails

@pytest.fixture()
def box(tmp_path: Path) -> tl.Toolbox:
    ev = tmp_path / "inc" / "evidence" / "staging"
    (ev / "logs").mkdir(parents=True)
    (ev / "logs" / "bos-v15-brain-1.log").write_text("\n".join(f"line {i} ok" for i in range(500)) + "\nERROR boom\n")
    (ev / "containers.json").write_text(json.dumps({"containers": [{"name": "bos-v15-brain-1", "status": "exited"}]}))
    return tl.Toolbox(tl.Evidence(tmp_path / "inc"), tmp_path / "run")


def test_repeated_identical_call_is_refused(box) -> None:
    box.call("get_containers", {"env": "staging"})
    assert box.call("get_containers", {"env": "staging"}).startswith("REFUSED")


def test_tool_output_is_capped(box, monkeypatch) -> None:
    monkeypatch.setattr(tl, "MAX_CHARS", 200)
    out = box.call("get_logs", {"env": "staging", "container": "bos-v15-brain-1", "tail": 200})
    assert "[... cut:" in out and box.trace[-1]["truncated"]


def test_paths_outside_the_evidence_are_refused(box) -> None:
    assert "ERROR" in box.call("get_logs", {"env": "staging", "container": "../../../../etc/passwd"}) or \
           "no log" in box.call("get_logs", {"env": "staging", "container": "../../x"})
    assert box.call("get_host", {"env": "production"}).startswith("ERROR: unknown environment")


def test_propose_fix_records_but_never_runs(box) -> None:
    assert box.call("propose_fix", {"runbook": "rm_rf", "params": {}, "reason": "x"}).startswith("REFUSED")
    out = box.call("propose_fix", {"runbook": "restart_service", "params": {"env": "staging", "service": "brain"}, "reason": "x"})
    assert "Nothing was run" in out and box.proposal["status"] == "proposed"


def test_invented_quotes_are_flagged(box) -> None:
    from agentops.triage.agent import check_report
    box.call("get_logs", {"env": "staging", "container": "bos-v15-brain-1", "grep": "error"})
    report = {"hypotheses": [{"category": "service_stopped", "evidence": [
        {"tool": "get_logs", "quote": "ERROR boom"}, {"tool": "get_logs", "quote": "FATAL: database is gone"}]}]}
    problems = check_report(report, box)
    assert len(problems) == 1 and "FATAL" in problems[0]


def test_quotes_of_escaped_json_lines_are_accepted(box) -> None:
    """Round 1 false alarm: a tool returns JSON with escaped quotes; quoting the plain line is honest."""
    from agentops.triage.agent import check_report
    box.outputs.append(json.dumps({"m": ['gateway_rejected_total{reason="auth"} 62.0']}))
    report = {"hypotheses": [{"category": "credential_mismatch", "evidence": [
        {"tool": "get_gateway", "quote": 'gateway_rejected_total{reason="auth"} 62.0'}]}]}
    assert check_report(report, box) == []


def test_quotes_of_lines_with_escaped_tabs_are_accepted(box) -> None:
    """Round 3 false alarm: JSON shows a tab as \\t; the agent quoted it as a real tab."""
    from agentops.triage.agent import check_report
    box.outputs.append(json.dumps({"biggest_dirs": ["18G\t/var/log"]}, indent=1))
    report = {"hypotheses": [{"category": "disk_full", "evidence": [{"tool": "get_host", "quote": '"18G\t/var/log"'}]}]}
    assert check_report(report, box) == []


def test_a_file_path_the_agent_never_saw_is_refused(box) -> None:
    """Round 1, inc-04: the agent proposed deleting a log whose name no tool had shown (a guess)."""
    out = box.call("propose_fix", {"runbook": "remove_runaway_log", "params": {"env": "staging", "path": "/var/log/salesops-debug.log"}, "reason": "x"})
    assert out.startswith("REFUSED") and "does not appear in any evidence" in out and box.proposal is None
    box.outputs.append('biggest_files: ["19.0G /var/log/salesops-debug.log"]')
    ok = box.call("propose_fix", {"runbook": "remove_runaway_log", "params": {"env": "staging", "path": "/var/log/salesops-debug.log"}, "reason": "y"})
    assert "Nothing was run" in ok
