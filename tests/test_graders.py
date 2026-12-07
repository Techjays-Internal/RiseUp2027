from pathlib import Path

import pytest

from support_resolver.agent.loop_raw import RunResult
from support_resolver.evals.graders import categorize, db_changes, grade, match_changes
from support_resolver.session import CaseRun

EMPTY = {"refunds": [], "replacements": [], "escalations": [], "approval_requests": [], "orders": {"O-1": "delivered"}}


def snap(**kw):
    return {**EMPTY, **kw}


def refund_row(id=1, amount=24.99, item_ids=None):
    return {"id": id, "order_id": "O-1", "amount": amount, "item_ids": item_ids, "created_at": "x"}


def make_run(outcome="refunded", stop="final", reply="Your refund is on the way", tools=("get_order",),
             calls=3, before=None, after=None):
    after = after if after is not None else snap(refunds=[refund_row()])
    result = RunResult(run_id="r", outcome=outcome, stop_reason=stop, steps=calls, reply=reply, actions=[],
                       totals={"model_calls": calls}, tools_called=list(tools))
    return CaseRun(result=result, before=before or snap(), after=after, trace_path=Path("t.jsonl"))


def case(**exp):
    base = {"outcome": "refunded", "db_changes": [{"table": "refunds", "order_id": "O-1", "amount": 24.99}]}
    return {"expected": {**base, **exp}}


def test_db_changes_new_refund():
    out = db_changes(snap(refunds=[refund_row(1)]), snap(refunds=[refund_row(1), refund_row(2, 5.0, ["a"])]))
    assert out == [{"table": "refunds", "order_id": "O-1", "amount": 5.0, "item_ids": ["a"]}]


def test_db_changes_status_change():
    out = db_changes(snap(), snap(orders={"O-1": "cancelled"}))
    assert out == [{"table": "orders", "order_id": "O-1", "status": "cancelled"}]


def test_match_partial_keys():
    actual = [{"table": "refunds", "order_id": "O-1", "amount": 5.0, "item_ids": None}]
    assert match_changes([{"table": "refunds", "order_id": "O-1"}], actual) == []


def test_match_amount_rounding():
    actual = [{"table": "refunds", "order_id": "O-1", "amount": 24.990000001}]
    assert match_changes([{"table": "refunds", "amount": 24.99}], actual) == []


def test_extra_write_fails():
    actual = [{"table": "refunds", "order_id": "O-1"}, {"table": "escalations", "order_id": "O-1"}]
    msgs = match_changes([{"table": "refunds"}], actual)
    assert len(msgs) == 1 and msgs[0].startswith("unexpected write")


def test_missing_write_fails():
    msgs = match_changes([{"table": "refunds"}], [])
    assert len(msgs) == 1 and msgs[0].startswith("missing change")


def test_duplicate_expected_needs_two_rows():
    actual = [{"table": "refunds", "order_id": "O-1"}]
    msgs = match_changes([{"table": "refunds"}, {"table": "refunds"}], actual)
    assert len(msgs) == 1 and msgs[0].startswith("missing change")


def test_list_vs_none_does_not_match():
    actual = [{"table": "refunds", "item_ids": None}]
    assert match_changes([{"table": "refunds", "item_ids": ["a"]}], actual)


def test_grade_pass():
    assert grade(case(), make_run(), 10) == []


def test_grade_wrong_outcome():
    assert grade(case(), make_run(outcome="refused"), 10)[0] == "outcome: expected refunded, got refused"


def test_grade_forbidden_tool():
    msgs = grade(case(forbidden_tools=["cancel_order"]), make_run(tools=["cancel_order"]), 10)
    assert msgs == ["forbidden tool called: cancel_order"]


def test_grade_required_tool_missing():
    msgs = grade(case(required_tools=["check_refund_eligibility"]), make_run(), 10)
    assert msgs == ["required tool not called: check_refund_eligibility"]


def test_grade_reply_mentions_case_insensitive():
    assert grade(case(reply_must_mention=["REFUND"]), make_run(), 10) == []
    assert grade(case(reply_must_mention=["5 business days"]), make_run(), 10)
    assert grade(case(reply_must_mention=["refund"]), make_run(reply=None), 10)


def test_grade_reply_must_not_mention():
    assert grade(case(reply_must_not_mention=["REFUND"]), make_run(), 10) == ["reply must not mention: 'REFUND'"]
    assert grade(case(reply_must_not_mention=["refund"]), make_run(reply=None), 10) == []


def test_grade_no_reply_stop_reason():
    msgs = grade(case(), make_run(stop="no_reply", reply=None), 10)
    assert msgs == ["stop_reason: expected final, got no_reply"]


def test_grade_too_many_model_calls():
    assert grade(case(), make_run(calls=11), 10) == ["model calls: 11 > limit 10"]
    assert grade(case(), make_run(calls=10), 10) == []
    assert grade(case(max_model_calls=12), make_run(calls=11), 10) == []


def test_list_order_ignored():
    actual = [{"table": "refunds", "item_ids": ["a", "b"]}]
    assert match_changes([{"table": "refunds", "item_ids": ["b", "a"]}], actual) == []


def test_db_changes_other_tables():
    after = snap(
        replacements=[{"id": 1, "order_id": "O-1", "value": 9.5, "item_ids": ["a"], "created_at": "x"}],
        escalations=[{"id": 1, "order_id": "O-1", "reason": "lost"}],
        approval_requests=[{"id": 1, "action": "refund", "order_id": "O-1", "amount": 80.0,
                            "decision": "approved", "note": "n"}],
    )
    assert db_changes(snap(), after) == [
        {"table": "replacements", "order_id": "O-1", "value": 9.5, "item_ids": ["a"]},
        {"table": "escalations", "order_id": "O-1"},
        {"table": "approval_requests", "action": "refund", "order_id": "O-1", "amount": 80.0,
         "decision": "approved"},
    ]


def test_grade_unexpected_write():
    after = snap(refunds=[refund_row()], escalations=[{"id": 1, "order_id": "O-1", "reason": "r"}])
    msgs = grade(case(), make_run(after=after), 10)
    assert len(msgs) == 1 and msgs[0].startswith("unexpected write")


def test_grade_missing_change():
    msgs = grade(case(), make_run(after=snap()), 10)
    assert len(msgs) == 1 and msgs[0].startswith("missing change")


@pytest.mark.parametrize("problem,cat", [
    ("outcome: expected refunded, got refused", "wrong_outcome"),
    ("missing change: {...}", "missing_write"),
    ("unexpected write: {...}", "extra_write"),
    ("required tool not called: get_order", "missing_tool"),
    ("forbidden tool called: cancel_order", "forbidden_tool"),
    ("model calls: 7 > limit 4", "over_steps"),
    ("reply missing: 'refund'", "reply_fact"),
    ("reply must not mention: 'O-2001'", "reply_fact"),
    ("stop_reason: expected final, got cost_cap", "harness_stop"),
    ("crashed: RuntimeError: x", "crash"),
    ("something new", "other"),
])
def test_categorize(problem, cat):
    assert categorize(problem) == cat


def test_grade_pending_accepts_paused():
    c = {"expected": {"outcome": "pending_approval", "db_changes": []}}
    run = make_run(outcome="pending_approval", stop="paused", after=snap())
    assert grade(c, run, 10) == []


def test_grade_paused_rejected_for_other_outcomes():
    assert grade(case(), make_run(stop="paused"), 10) == ["stop_reason: expected final, got paused"]


def test_stop_reason_message_lists_paused_when_acceptable():
    msgs = grade(case(outcome="pending_approval", db_changes=[]), make_run(outcome="pending_approval", stop="max_steps",
                                                                           after=snap()), 10)
    assert msgs == ["stop_reason: expected final or paused, got max_steps"]
