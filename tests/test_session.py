import json

from support_resolver.config import Settings
from support_resolver.session import AGENTS, run_case
from support_resolver.tools import call_tool

MAYA = "maya.k@example.com"
TICKET = {"from": MAYA, "subject": "refund", "body": "please refund O-1042"}
OVERRIDES = {"orders": [{"id": "O-1042", "customer_email": MAYA, "status": "delivered",
                         "delivered_days_ago": 5, "total": 24.99}]}


def _settings(tmp_path):
    return Settings(base_url="http://x", api_key="k", model="m", runs_dir=tmp_path)


def _stub(ticket, ctx, settings, tracer):
    call_tool("issue_refund", json.dumps({"order_id": "O-1042", "reason": "damaged"}), ctx)
    call_tool("send_reply", json.dumps({"message": "Refunded.", "kind": "resolution"}), ctx)
    from support_resolver.agent.outcome import derive_outcome
    from support_resolver.agent.loop_raw import RunResult
    return RunResult(run_id=tracer.run_id, outcome=derive_outcome(ctx.actions), stop_reason="final",
                     steps=1, reply="Refunded.", actions=ctx.actions,
                     totals={}, tools_called=["issue_refund", "send_reply"])


def test_run_case_snapshots_before_and_after(tmp_path):
    run = run_case(TICKET, OVERRIDES, None, _settings(tmp_path), "c1", agent=_stub)
    assert run.before["refunds"] == []
    assert len(run.after["refunds"]) == 1
    assert run.after["orders"]["O-1042"] == run.before["orders"]["O-1042"]
    assert not (tmp_path / "c1.db").exists()
    assert run.trace_path == tmp_path / "c1.jsonl"


def test_run_case_keep_db(tmp_path):
    run_case(TICKET, OVERRIDES, None, _settings(tmp_path), "c2", agent=_stub, keep_db=True)
    assert (tmp_path / "c2.db").exists()


def test_run_case_cleans_up_when_agent_raises(tmp_path):
    def boom(*a):
        raise RuntimeError("x")

    try:
        run_case(TICKET, OVERRIDES, None, _settings(tmp_path), "c3", agent=boom)
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected RuntimeError")
    assert not (tmp_path / "c3.db").exists()


def test_agents_registry():
    assert set(AGENTS) == {"langgraph", "raw"}
