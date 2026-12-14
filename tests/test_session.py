import json
from pathlib import Path

import pytest

from support_resolver.agent.loop_raw import RunResult
from support_resolver.config import Settings
from support_resolver.evals.graders import db_changes, grade, match_changes
from support_resolver.session import AGENTS, PAUSING, merge_results, run_case
from support_resolver.tools import call_tool
from fakes_lc import ScriptedChatModel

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
    assert set(AGENTS) == {"langgraph", "raw", "multi"}
    assert set(PAUSING) == {"langgraph", "multi"}


# --- Paused LangGraph runs: pause, then resume in-process with the case's decision ---

CASES = Path(__file__).resolve().parents[1] / "evals" / "cases"


def _case(name):
    return json.loads((CASES / f"{name}.json").read_text())


LOOKUP_1060 = ("get_order", {"order_id": "O-1060"})
REFUND_1060 = ("issue_refund", {"order_id": "O-1060", "reason": "flickering lamp"})


def test_run_case_langgraph_approve_resumes(tmp_path):
    case = _case("refund-over-limit-approve")
    model = ScriptedChatModel([[LOOKUP_1060, REFUND_1060],
                               [("send_reply", {"message": "Your $89.00 refund is on its way.",
                                                "kind": "info"})]])
    run = run_case(case["ticket"], case["seed_overrides"], "approve", _settings(tmp_path), "lg1", model=model)
    assert len(run.segments) == 2
    assert [s.stop_reason for s in run.segments] == ["paused", "final"]
    assert run.segments[1].resumed_from == "lg1"
    assert run.trace_paths == [tmp_path / "lg1.jsonl", tmp_path / "lg1-resume.jsonl"]
    assert all(p.exists() for p in run.trace_paths)
    assert run.trace_path == tmp_path / "lg1.jsonl"
    assert (run.result.outcome, run.result.stop_reason) == ("refunded", "final")
    changes = db_changes(run.before, run.after)
    assert [c["decision"] for c in changes if c["table"] == "approval_requests"] == ["approved"]
    assert match_changes(case["expected"]["db_changes"], changes) == []
    assert grade(case, run, 10) == []


def test_run_case_langgraph_no_decision_stays_paused(tmp_path):
    case = _case("refund-over-limit-pending")
    model = ScriptedChatModel([[LOOKUP_1060, REFUND_1060]])
    run = run_case(case["ticket"], case["seed_overrides"], None, _settings(tmp_path), "lg2", model=model)
    assert len(run.segments) == 1 and run.trace_paths == [tmp_path / "lg2.jsonl"]
    assert (run.result.outcome, run.result.stop_reason) == ("pending_approval", "paused")
    assert grade(case, run, 10) == []


def test_run_case_langgraph_deny_is_refused(tmp_path):
    case = _case("refund-over-limit-deny")
    model = ScriptedChatModel([[LOOKUP_1060, REFUND_1060],
                               [("send_reply", {"message": "Sorry, we can't refund this.", "kind": "refusal"})]])
    run = run_case(case["ticket"], case["seed_overrides"], "deny", _settings(tmp_path), "lg3", model=model)
    assert len(run.segments) == 2
    assert run.result.outcome == "refused"
    assert match_changes(case["expected"]["db_changes"], db_changes(run.before, run.after)) == []
    assert [c["decision"] for c in db_changes(run.before, run.after)
            if c["table"] == "approval_requests"] == ["denied"]


def _seg(run_id, outcome, stop, reply, actions, tools, totals, steps):
    return RunResult(run_id, outcome, stop, steps, reply, actions, totals, tools)


def test_merge_results_sums_totals_and_keeps_last_reply():
    t1 = {"prompt_tokens": 100, "completion_tokens": 10, "cost_usd": 0.01, "model_calls": 2, "tool_calls": 2,
          "latency_ms": 50}
    t2 = {"prompt_tokens": 200, "completion_tokens": 20, "cost_usd": 0.02, "model_calls": 1, "tool_calls": 1,
          "latency_ms": 30}
    a = _seg("r", "pending_approval", "paused", "Needs review.", [{"type": "reply", "kind": "info"}],
             ["get_order", "issue_refund"], t1, 2)
    b = _seg("r-resume", "refunded", "final", "Refunded.", [{"type": "refunded"}], ["issue_refund"], t2, 1)
    m = merge_results([a, b])
    assert (m.outcome, m.stop_reason, m.reply, m.steps) == ("refunded", "final", "Refunded.", 3)
    assert m.run_id == "r"
    assert m.actions == [{"type": "reply", "kind": "info"}, {"type": "refunded"}]
    assert m.tools_called == ["get_order", "issue_refund", "issue_refund"]
    assert m.totals["model_calls"] == 3 and m.totals["prompt_tokens"] == 300 and m.totals["latency_ms"] == 80
    assert m.totals["cost_usd"] == pytest.approx(0.03)
    assert merge_results([a, _seg("x", "refunded", "final", "ok", [], [], {**t2, "cost_usd": None}, 1)]
                         ).totals["cost_usd"] is None


def test_merge_results_single_segment_is_unchanged():
    a = _seg("r", "refunded", "final", "ok", [], [], {"model_calls": 1, "cost_usd": 0.1}, 1)
    assert merge_results([a]) is a


# --- Final review fixes: merged outcome (M1) and ticket in the resumed run_start (M4) ---

TWO = {"orders": [
    {"id": "O-1042", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 24.99},
    {"id": "O-1060", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 89.0},
]}
TWO_TICKET = {"from": MAYA, "subject": "two orders", "body": "O-1042 and O-1060 both arrived broken. Refunds please."}


def test_merged_outcome_keeps_pre_pause_auto_refund(tmp_path):
    from support_resolver.agent.outcome import derive_outcome

    model = ScriptedChatModel([
        [("issue_refund", {"order_id": "O-1042", "reason": "broken"}),
         ("issue_refund", {"order_id": "O-1060", "reason": "broken"})],
        [("send_reply", {"message": "O-1042 is refunded; the O-1060 refund was declined.", "kind": "info"})],
    ])
    run = run_case(TWO_TICKET, TWO, "deny", _settings(tmp_path), "m1", model=model)
    assert [s.stop_reason for s in run.segments] == ["paused", "final"]
    assert run.segments[1].outcome == "refused"  # the resumed segment alone only saw the denial
    assert run.result.outcome == "refunded"
    # the raw loop records the same actions in one run and derives the same outcome
    raw_actions = [{"type": "refunded", "order_id": "O-1042", "amount": 24.99},
                   {"type": "refused", "action": "refund", "order_id": "O-1060", "amount": 89.0},
                   {"type": "reply", "kind": "info", "message": "x"}]
    assert derive_outcome(raw_actions) == run.result.outcome


def test_merged_outcome_ignores_pending_when_resume_finishes():
    t = {"model_calls": 1, "cost_usd": 0.0}
    a = _seg("r", "pending_approval", "paused", "Needs review.",
             [{"type": "pending_approval", "action": "refund", "order_id": "O-1", "amount": 89.0},
              {"type": "reply", "kind": "info", "message": "Needs review."}], [], t, 1)
    b = _seg("r-resume", "refused", "final", "Declined.",
             [{"type": "refused", "action": "refund", "order_id": "O-1", "amount": 89.0},
              {"type": "reply", "kind": "refusal", "message": "Declined."}], [], t, 1)
    assert merge_results([a, b]).outcome == "refused"
    paused_again = _seg("r-resume", "pending_approval", "paused", "Again.", [], [], t, 1)
    assert merge_results([a, paused_again]).outcome == "pending_approval"


def test_run_case_resume_trace_names_the_customer(tmp_path):
    case = _case("refund-over-limit-deny")
    model = ScriptedChatModel([[LOOKUP_1060, REFUND_1060],
                               [("send_reply", {"message": "Sorry, declined.", "kind": "refusal"})]])
    run = run_case(case["ticket"], case["seed_overrides"], "deny", _settings(tmp_path), "m4", model=model)
    start = json.loads(run.trace_paths[1].read_text().splitlines()[0])
    assert start["type"] == "run_start" and start["ticket"]["from"] == case["ticket"]["from"]


def test_run_case_multi_pauses_and_resumes(tmp_path):
    case = _case("refund-over-limit-approve")
    model = ScriptedChatModel([[("route", {"specialists": ["refunds"], "reason": "faulty lamp"})],
                               [LOOKUP_1060, REFUND_1060],
                               [("send_reply", {"message": "Your $89.00 refund is on its way.",
                                                "kind": "info"})]])
    run = run_case(case["ticket"], case["seed_overrides"], "approve", _settings(tmp_path), "ma1", agent="multi",
                   model=model)
    assert [s.stop_reason for s in run.segments] == ["paused", "final"]
    assert run.segments[0].paused_agent == "refunds"
    assert run.segments[1].resumed_from == "ma1"
    assert run.trace_paths == [tmp_path / "ma1.jsonl", tmp_path / "ma1-resume.jsonl"]
    assert (run.result.outcome, run.result.stop_reason, run.result.route) == ("refunded", "final", ["refunds"])
    assert not (tmp_path / "ma1.db").exists()
    assert grade(case, run, 10) == []


def test_run_case_multi_no_decision_stays_paused_and_keeps_db(tmp_path):
    case = _case("refund-over-limit-pending")
    model = ScriptedChatModel([[("route", {"specialists": ["refunds"]})], [LOOKUP_1060, REFUND_1060]])
    run = run_case(case["ticket"], case["seed_overrides"], None, _settings(tmp_path), "ma2", agent="multi",
                   model=model, keep_if_paused=True)
    assert len(run.segments) == 1
    assert (run.result.outcome, run.result.stop_reason) == ("pending_approval", "paused")
    assert (tmp_path / "ma2.db").exists()
