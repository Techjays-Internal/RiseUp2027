"""Payment hold end to end: graph pause (LangGraph interrupt), SQLite checkpoint, resume in a new session, register."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest

from verdictiq.actions.hold import ActionRefused, HoldProposal, Register, RegisterCorrupt
from verdictiq.config import get_settings
from verdictiq.graph import list_pending, open_checkpointer, resume_case, run_case
from verdictiq.llm import MockLLM
from verdictiq.models import CaseBundle, Verdict
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer, load_trace

PACK = load_pack_by_id("freight_ratecard")
CASES = Path(__file__).resolve().parents[1] / "data" / "cases"
CASE_01, CASE_04 = CASES / "freight" / "case_01", CASES / "freight" / "case_04"
H04 = CASES / "freight_harness" / "h04_duplicate_no_hold"


@pytest.fixture
def env(tmp_path):
    runs = tmp_path / "runs"
    cp = open_checkpointer(runs / "checkpoints.sqlite")
    reg = Register(tmp_path / "holds" / "register.jsonl")
    yield {"runs": runs, "cp": cp, "reg": reg, "db": runs / "checkpoints.sqlite"}
    cp.conn.close()


def _llm(**kw):
    return MockLLM(get_settings("mock"), **kw)


def _pause(env, case=CASE_04, llm=None):
    tracer = Tracer(runs_dir=env["runs"])
    state = run_case(case, PACK, llm or _llm(), tracer, actions=True, checkpointer=env["cp"], register=env["reg"])
    return state, tracer


def _resume(env, run_id, decision, cp=None, **kw):
    tracer = Tracer(run_id=run_id, runs_dir=env["runs"], append=True)
    return resume_case(run_id, decision, llm=_llm(), tracer=tracer, checkpointer=cp or env["cp"],
                       register=env["reg"], **kw), tracer


def test_pass_case_never_pauses(env):
    state, tracer = _pause(env, CASE_01)
    assert state["verdict"] == Verdict.PASS
    assert state["action_status"] == "none"
    assert state.get("hold_proposal") is None
    assert tracer.events[-1].kind == "run_end"
    assert not any(e.kind == "run_paused" for e in tracer.events)


def test_non_overcharge_mismatch_no_hold(env):
    state, tracer = _pause(env, H04)
    assert state["verdict"] == Verdict.MISMATCH and state["overcharge"] == 0
    assert state.get("hold_proposal") is None and state["action_status"] == "none"
    assert tracer.events[-1].kind == "run_end"


def test_overcharge_pauses_with_proposal(env):
    state, tracer = _pause(env)
    assert state["action_status"] == "awaiting_approval"
    p = state["hold_proposal"]
    assert p.disputed_amount == pytest.approx(623.04, abs=0.01)
    assert p.lines[0].line_id == "L2" and p.lines[0].allowed_rate == 2170.00
    assert p.run_id == tracer.run_id
    events = load_trace(tracer.path)
    assert events[-1].kind == "run_paused"
    assert not any(e.kind == "run_end" for e in events)
    assert events[-1].meta["active_ms"] >= 0
    assert env["reg"].records() == []  # nothing is written before approval


def test_approve_in_new_session_writes_held(env, caplog):
    caplog.set_level(logging.WARNING)
    state, tracer = _pause(env)
    run_id = tracer.run_id
    env["cp"].conn.close()
    cp2 = open_checkpointer(env["db"])  # a new session on the same file
    try:
        final, tracer2 = _resume(env, run_id, "approve", cp=cp2, by="alice")
        # the checkpoint round-tripped the Pydantic models and the Verdict enum
        assert isinstance(final["bundle"], CaseBundle)
        assert isinstance(final["hold_proposal"], HoldProposal)
        assert final["verdict"] is Verdict.MISMATCH
    finally:
        cp2.conn.close()
    env["cp"] = open_checkpointer(env["db"])  # for the fixture teardown
    serde_warnings = [r.getMessage() for r in caplog.records if "msgpack" in r.getMessage() or "unregistered" in r.getMessage()
                      or "Blocked" in r.getMessage()]
    assert serde_warnings == []  # every state type is on the explicit allowlist
    assert final["action_status"] == "held"
    recs = env["reg"].records()
    assert len(recs) == 1 and recs[0].decision == "held" and recs[0].by == "alice"
    assert recs[0].proposal.disputed_amount == pytest.approx(623.04, abs=0.01)
    events = load_trace(tracer2.path)
    kinds = [e.kind for e in events]
    assert kinds.count("run_end") == 1 and kinds[-1] == "run_end"
    pairs = [(e.kind, e.name) for e in events]
    assert (pairs.index(("approval", "requested")) < kinds.index("run_paused") < kinds.index("run_resumed")
            < pairs.index(("approval", "granted")) < pairs.index(("action", "written")))
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    end = events[-1]
    assert end.meta["approval_wait_s"] >= 0
    assert end.meta["action_status"] == "held" and end.meta["recommendation"] == "hold_payment"
    for key in ("tool_steps", "tool_errors", "retries"):
        assert key in end.meta
    approval = next(e for e in events if e.kind == "approval" and e.name != "requested")
    assert approval.name == "granted" and approval.meta["by"] == "alice"
    action = next(e for e in events if e.kind == "action")
    assert action.name == "written" and action.meta["decision"] == "held"
    assert action.meta["path"] == str(env["reg"].path)


def test_reject_requires_reason_and_writes_rejected(env):
    _, tracer = _pause(env)
    for blank in ("", "   "):
        with pytest.raises(ActionRefused, match="reject needs --reason"):
            _resume(env, tracer.run_id, "reject", reason=blank)
    assert env["reg"].records() == []
    final, _ = _resume(env, tracer.run_id, "reject", reason="rate agreed by phone")
    assert final["action_status"] == "rejected"
    recs = env["reg"].records()
    assert len(recs) == 1 and recs[0].decision == "rejected" and recs[0].reason == "rate agreed by phone"
    assert recs[0].by == "local-user"


def test_double_hold_refused(env):
    _, t1 = _pause(env)
    _, t2 = _pause(env)
    _resume(env, t1.run_id, "approve")
    with pytest.raises(ActionRefused, match=f"already on hold \\(run {t1.run_id}\\)"):
        _resume(env, t2.run_id, "approve")
    assert len(env["reg"].records()) == 1


def test_resume_unknown_or_decided_run_refused(env):
    with pytest.raises(ActionRefused, match="no run nope-123"):
        _resume(env, "nope-123", "approve")
    _, t1 = _pause(env)
    _resume(env, t1.run_id, "approve")
    with pytest.raises(ActionRefused, match="is not awaiting approval"):
        _resume(env, t1.run_id, "approve")
    _, tpass = _pause(env, CASE_01)
    with pytest.raises(ActionRefused, match="is not awaiting approval"):
        _resume(env, tpass.run_id, "approve")
    assert len(env["reg"].records()) == 1


def test_corrupt_register_refuses_approve(env):
    _, tracer = _pause(env)
    env["reg"].path.parent.mkdir(parents=True, exist_ok=True)
    env["reg"].path.write_text("{not json\n", encoding="utf-8")
    with pytest.raises(RegisterCorrupt, match="line 1"):
        _resume(env, tracer.run_id, "approve")
    assert env["reg"].path.read_text(encoding="utf-8") == "{not json\n"
    assert [p["run_id"] for p in list_pending(env["cp"])] == [tracer.run_id]  # still awaiting


def test_list_pending(env):
    _, t1 = _pause(env)
    _, t2 = _pause(env)
    _pause(env, CASE_01)  # a finished run is not pending
    pending = list_pending(env["cp"])
    assert {p["run_id"] for p in pending} == {t1.run_id, t2.run_id}
    p = pending[0]
    assert set(p) == {"run_id", "case_id", "invoice_number", "disputed_amount", "currency", "proposed_at"}
    assert p["case_id"] == "case_04" and p["disputed_amount"] == pytest.approx(623.04, abs=0.01)
    _resume(env, t1.run_id, "approve")
    assert [p["run_id"] for p in list_pending(env["cp"])] == [t2.run_id]


def test_budget_stop_still_proposes_hold(env):
    """A budget stop mid-run still ends in the deterministic MISMATCH and a hold proposal."""
    llm = _llm(tokens=(20000, 2000))  # ~$0.09 per call against the default $0.10 cost cap
    state, tracer = _pause(env, llm=llm)
    stops = [e for e in tracer.events if e.kind == "budget_stop"]
    assert stops and stops[0].meta["cap"] == "cost"
    assert state["verdict"] == Verdict.MISMATCH
    assert state["action_status"] == "awaiting_approval"
    assert state["hold_proposal"].disputed_amount == pytest.approx(623.04, abs=0.01)


def test_approval_requested_event_before_pause(env):
    state, tracer = _pause(env)
    events = load_trace(tracer.path)
    req = [e for e in events if e.kind == "approval" and e.name == "requested"]
    assert len(req) == 1
    assert req[0].meta["disputed_amount"] == pytest.approx(state["hold_proposal"].disputed_amount)
    assert events.index(req[0]) < next(i for i, e in enumerate(events) if e.kind == "run_paused")


def _skipped(tracer):
    return [e for e in tracer.events if e.kind == "action" and e.name == "skipped"]


def test_action_skipped_not_overcharge(env):
    state, tracer = _pause(env, H04)
    assert state["verdict"] == Verdict.MISMATCH
    sk = _skipped(tracer)
    assert len(sk) == 1 and sk[0].meta["reason"] == "not_overcharge"


def test_action_skipped_no_action(env):
    tracer = Tracer(runs_dir=env["runs"])
    state = run_case(CASE_04, PACK, _llm(), tracer, actions=False)
    assert state["verdict"] == Verdict.MISMATCH and state["overcharge"] > 0
    sk = _skipped(tracer)
    assert len(sk) == 1 and sk[0].meta["reason"] == "no_action"


def test_no_action_skipped_event_on_pass_or_proposal(env):
    _, tracer = _pause(env, CASE_01)
    assert _skipped(tracer) == []
    _, tracer = _pause(env)
    assert _skipped(tracer) == []


def test_unwritable_register_refused_before_resume(env, tmp_path):
    """Preflight: the register cannot be opened, so approve is refused and the run stays paused."""
    state, tracer = _pause(env)
    run_id = tracer.run_id
    blocker = tmp_path / "blocked"
    blocker.write_text("a file, not a folder")
    env["reg"] = Register(blocker / "register.jsonl")
    with pytest.raises(ActionRefused, match="register"):
        _resume(env, run_id, "approve")
    assert [p["run_id"] for p in list_pending(env["cp"])] == [run_id]
    env["reg"] = Register(tmp_path / "holds" / "register.jsonl")
    final, _ = _resume(env, run_id, "approve")
    assert final["action_status"] == "held" and len(env["reg"].records()) == 1


def test_register_write_failure_then_retry_succeeds(env, monkeypatch):
    """The append fails after LangGraph saved the approval: the run stays resumable and a fresh approve works."""
    state, tracer = _pause(env)
    run_id = tracer.run_id
    real_append = Register.append
    calls = {"n": 0}

    def flaky(self, rec):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("disk full")
        real_append(self, rec)
    monkeypatch.setattr(Register, "append", flaky)
    with pytest.raises(OSError, match="disk full"):
        _resume(env, run_id, "approve", by="alice")
    assert env["reg"].records() == []
    assert [p["run_id"] for p in list_pending(env["cp"])] == [run_id]
    final, tracer2 = _resume(env, run_id, "approve", by="bob")
    assert final["action_status"] == "held"
    recs = env["reg"].records()
    assert len(recs) == 1 and recs[0].decision == "held" and recs[0].by == "bob"  # the fresh decision, not the stale one
    assert list_pending(env["cp"]) == []
    with pytest.raises(ActionRefused, match="not awaiting approval"):
        _resume(env, run_id, "approve")
    assert len(env["reg"].records()) == 1


def test_register_write_failure_then_reject_on_retry(env, monkeypatch):
    state, tracer = _pause(env)
    run_id = tracer.run_id
    monkeypatch.setattr(Register, "append", lambda self, rec: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        _resume(env, run_id, "approve")
    monkeypatch.undo()
    final, _ = _resume(env, run_id, "reject", reason="vendor called")
    recs = env["reg"].records()
    assert final["action_status"] == "rejected" and len(recs) == 1 and recs[0].decision == "rejected"
