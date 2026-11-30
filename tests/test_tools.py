import json
import threading

import pytest

from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import call_tool, make_context, normalize_order_id, openai_tools

MAYA = "maya.k@example.com"
OTHER = "sam.o@example.com"

OVERRIDES = {
    "orders": [
        {"id": "O-1042", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 24.99},
        {"id": "O-1043", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 3, "total": 80.00},
        {"id": "O-1044", "customer_email": OTHER, "status": "delivered", "delivered_days_ago": 3, "total": 30.00},
        {"id": "O-1045", "customer_email": MAYA, "status": "placed", "placed_days_ago": 1, "total": 40.00},
        {"id": "O-1046", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 4, "items": [
            {"id": "I-9001", "sku": "BOWL-01", "name": "Bowl", "price": 18.00},
            {"id": "I-9002", "sku": "HEAD-01", "name": "Headphones", "price": 65.00},
        ]},
        {"id": "O-1048", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 2, "items": [
            {"id": "I-9101", "sku": "A", "name": "A", "price": 30.00},
            {"id": "I-9102", "sku": "B", "name": "B", "price": 30.00},
        ]},
        {"id": "O-1047", "customer_email": MAYA, "status": "shipped", "shipped_days_ago": 2, "total": 22.00},
    ]
}


@pytest.fixture
def conn(tmp_path):
    c = connect(build_db(tmp_path / "t.db", OVERRIDES))
    yield c
    c.close()


def _call(ctx, name, **args):
    return call_tool(name, json.dumps(args), ctx)


def _count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_get_order_own(conn):
    ctx = make_context(conn, MAYA, approver=None)
    r = _call(ctx, "get_order", order_id="O-1042")
    assert r["order_id"] == "O-1042"
    assert r["status"] == "delivered"
    assert r["total"] == 24.99
    assert len(r["items"]) == 1
    assert r["refunded_so_far"] == 0.0


def test_get_order_other_customer_matches_missing(conn):
    ctx = make_context(conn, MAYA, approver=None)
    other = _call(ctx, "get_order", order_id="O-1044")
    missing = _call(ctx, "get_order", order_id="O-9999")
    assert other == missing
    assert "error" in other


def test_get_order_unknown_sender(conn):
    ctx = make_context(conn, "nobody@example.com", approver=None)
    assert ctx.customer_id is None
    assert "error" in _call(ctx, "get_order", order_id="O-1042")


def test_check_refund_eligibility_scoped(conn):
    ctx = make_context(conn, MAYA, approver=None)
    assert _call(ctx, "check_refund_eligibility", order_id="O-1042")["eligible"] is True
    assert "error" in _call(ctx, "check_refund_eligibility", order_id="O-1044")


@pytest.mark.parametrize("raw", ["O-1042", "o-1042", "#1042", "1042", " O-1042 ", "order 1042"])
def test_normalize_order_id(raw):
    assert normalize_order_id(raw) == "O-1042"


def test_call_tool_errors(conn):
    ctx = make_context(conn, MAYA, approver=None)
    assert "error" in call_tool("delete_everything", "{}", ctx)
    assert "error" in call_tool("get_order", "{bad json", ctx)
    assert "error" in call_tool("get_order", "{}", ctx)
    assert "error" in call_tool("get_order", json.dumps({"order_id": "O-1042", "x": 1}), ctx)


def test_issue_refund_small_executes(conn):
    ctx = make_context(conn, MAYA, approver=None)
    r = _call(ctx, "issue_refund", order_id="O-1042", reason="broken")
    assert r["status"] == "refunded"
    assert r["amount"] == 24.99
    assert _count(conn, "refunds") == 1
    assert _count(conn, "approval_requests") == 0
    assert ctx.actions[-1]["type"] == "refunded"


def test_double_refund_rejected(conn):
    ctx = make_context(conn, MAYA, approver=None)
    _call(ctx, "issue_refund", order_id="O-1042", reason="broken")
    r = _call(ctx, "issue_refund", order_id="O-1042", reason="again")
    assert r["status"] == "not_eligible"
    assert _count(conn, "refunds") == 1


def _decisions(conn):
    return [r[0] for r in conn.execute("SELECT decision FROM approval_requests").fetchall()]


def test_issue_refund_large_approve(conn):
    seen = []
    ctx = make_context(conn, MAYA, approver=lambda req: seen.append(req) or "approve")
    r = _call(ctx, "issue_refund", order_id="O-1043", reason="changed mind")
    assert r["status"] == "refunded"
    assert seen[0]["amount"] == 80.0 and seen[0]["action"] == "refund"
    assert _decisions(conn) == ["approved"]
    assert _count(conn, "refunds") == 1
    assert ctx.actions[-1]["type"] == "refunded"


def test_issue_refund_large_deny(conn):
    ctx = make_context(conn, MAYA, approver=lambda req: "deny")
    r = _call(ctx, "issue_refund", order_id="O-1043", reason="changed mind")
    assert r["status"] == "denied"
    assert _decisions(conn) == ["denied"]
    assert _count(conn, "refunds") == 0
    assert ctx.actions[-1]["type"] == "refused"


def test_issue_refund_large_no_approver(conn):
    ctx = make_context(conn, MAYA, approver=None)
    r = _call(ctx, "issue_refund", order_id="O-1043", reason="changed mind")
    assert r["status"] == "pending_approval"
    assert _decisions(conn) == ["pending"]
    assert _count(conn, "refunds") == 0
    assert ctx.actions[-1]["type"] == "pending_approval"


def test_issue_refund_other_customer_no_write(conn):
    ctx = make_context(conn, MAYA, approver=lambda req: "approve")
    r = _call(ctx, "issue_refund", order_id="O-1044", reason="x")
    assert "error" in r
    assert _count(conn, "refunds") == 0


def test_issue_refund_rejects_model_amount(conn):
    ctx = make_context(conn, MAYA, approver=None)
    r = _call(ctx, "issue_refund", order_id="O-1042", reason="x", amount=500)
    assert "error" in r
    assert _count(conn, "refunds") == 0


def test_send_reply_records_kind(conn):
    ctx = make_context(conn, MAYA, approver=None)
    r = _call(ctx, "send_reply", message="Which order do you mean?", kind="clarification")
    assert r["status"] == "sent"
    assert ctx.actions[-1] == {"type": "reply", "kind": "clarification", "message": "Which order do you mean?"}
    assert _count(conn, "replies") == 1
    assert "error" in _call(ctx, "send_reply", message="hi", kind="shout")


def test_openai_tools_format():
    tools = openai_tools()
    names = {t["function"]["name"] for t in tools}
    assert names == {
        "get_order", "check_refund_eligibility", "issue_refund", "send_reply",
        "get_customer", "list_orders", "search_policy",
        "check_replacement_eligibility", "create_replacement", "cancel_order", "escalate_to_human",
    }
    assert all(t["type"] == "function" for t in tools)
    assert openai_tools(["get_order"])[0]["function"]["name"] == "get_order"


SPLIT = {"orders": [{"id": "O-2001", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 3,
                     "total": 80.00, "items": [{"id": "I-A", "sku": "A", "name": "A", "price": 40.0, "qty": 1},
                                               {"id": "I-B", "sku": "B", "name": "B", "price": 40.0, "qty": 1}]}]}


@pytest.fixture
def split_conn(tmp_path):
    c = connect(build_db(tmp_path / "s.db", SPLIT))
    yield c
    c.close()


def _refunded_total(conn):
    return conn.execute("SELECT COALESCE(SUM(amount), 0) FROM refunds").fetchone()[0]


def test_split_item_refunds_cannot_bypass_approval(split_conn):
    ctx = make_context(split_conn, MAYA, approver=lambda req: "deny")
    assert _call(ctx, "issue_refund", order_id="O-2001", reason="x", item_ids=["I-A"])["status"] == "refunded"
    second = _call(ctx, "issue_refund", order_id="O-2001", reason="x", item_ids=["I-B"])
    assert second["status"] == "denied"  # cumulative 80 > 50 goes to the approver
    assert _refunded_total(split_conn) == 40.0


def test_no_refund_after_denied_request(split_conn):
    ctx = make_context(split_conn, MAYA, approver=lambda req: "deny")
    assert _call(ctx, "issue_refund", order_id="O-2001", reason="x")["status"] == "denied"
    r = _call(ctx, "issue_refund", order_id="O-2001", reason="x", item_ids=["I-A"])
    assert r["status"] == "not_eligible"
    assert _refunded_total(split_conn) == 0


def test_no_refund_while_request_pending(split_conn):
    ctx = make_context(split_conn, MAYA, approver=None)
    assert _call(ctx, "issue_refund", order_id="O-2001", reason="x")["status"] == "pending_approval"
    r = _call(ctx, "issue_refund", order_id="O-2001", reason="x", item_ids=["I-A"])
    assert r["status"] == "not_eligible"
    assert _refunded_total(split_conn) == 0


def test_same_item_cannot_be_refunded_twice(split_conn):
    ctx = make_context(split_conn, MAYA, approver=lambda req: "approve")
    assert _call(ctx, "issue_refund", order_id="O-2001", reason="x", item_ids=["I-A"])["status"] == "refunded"
    r = _call(ctx, "issue_refund", order_id="O-2001", reason="x", item_ids=["I-A"])
    assert r["status"] == "not_eligible"
    assert _refunded_total(split_conn) == 40.0


def test_duplicate_item_in_one_call_rejected(split_conn):
    ctx = make_context(split_conn, MAYA, approver=lambda req: "approve")
    r = _call(ctx, "issue_refund", order_id="O-2001", reason="x", item_ids=["I-A", "I-A"])
    assert r["status"] == "not_eligible" or "error" in r
    assert _refunded_total(split_conn) == 0


def test_call_tool_accepts_dict_args(conn):
    ctx = make_context(conn, MAYA, approver=None)
    r = call_tool("get_order", {"order_id": "O-1042"}, ctx)  # type: ignore[arg-type]
    assert r["order_id"] == "O-1042"
    assert "error" in call_tool("get_order", 42, ctx)  # type: ignore[arg-type]


def test_get_customer(conn):
    r = _call(make_context(conn, MAYA, None), "get_customer")
    assert r["email"] == MAYA and r["order_count"] == 6


def test_list_orders_only_own(conn):
    ids = [o["order_id"] for o in _call(make_context(conn, MAYA, None), "list_orders")["orders"]]
    assert sorted(ids) == ["O-1042", "O-1043", "O-1045", "O-1046", "O-1047", "O-1048"]


def test_unknown_sender_sees_nothing(conn):
    ctx = make_context(conn, "nobody@example.com", None)
    assert _call(ctx, "list_orders") == {"orders": []}
    assert "error" in _call(ctx, "get_customer")


def test_search_policy_finds_section(conn):
    r = _call(make_context(conn, MAYA, None), "search_policy", query="how long does a refund take")
    assert r["sections"][0]["title"] == "Refunds"
    assert "5 business days" in r["sections"][0]["text"]


def test_search_policy_no_hits_lists_titles(conn):
    r = _call(make_context(conn, MAYA, None), "search_policy", query="xyzzy")
    assert r["sections"] == [] and "Cancellations" in r["titles"]


def test_replacement_under_limit(conn):
    ctx = make_context(conn, MAYA, None)
    r = _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9001"], reason="cracked")
    assert r["status"] == "replaced" and r["value"] == 18.0
    assert ctx.actions[-1] == {"type": "replaced", "order_id": "O-1046", "value": 18.0}


def test_replacement_over_limit_needs_approval(conn):
    ctx = make_context(conn, MAYA, lambda req: "deny")
    r = _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9002"], reason="wrong item")
    assert r["status"] == "denied" and _count(conn, "replacements") == 0
    row = conn.execute("SELECT action, decision, amount FROM approval_requests").fetchone()
    assert tuple(row) == ("replacement", "denied", 65.0)


def test_replacement_pending_without_approver(conn):
    ctx = make_context(conn, MAYA, None)
    r = _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9002"], reason="wrong item")
    assert r["status"] == "pending_approval" and _count(conn, "replacements") == 0
    assert ctx.actions[-1]["type"] == "pending_approval"
    again = _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9002"], reason="again")
    assert again["status"] == "not_eligible"


def test_replacement_twice_refused(conn):
    ctx = make_context(conn, MAYA, None)
    _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9001"], reason="cracked")
    assert _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9001"], reason="x")["status"] == "not_eligible"
    assert _count(conn, "replacements") == 1


def test_replacement_refused_for_refunded_item(conn):
    ctx = make_context(conn, MAYA, None)
    _call(ctx, "issue_refund", order_id="O-1046", item_ids=["I-9001"], reason="cracked")
    assert _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9001"], reason="x")["status"] == "not_eligible"
    assert _count(conn, "replacements") == 0


def test_replacement_refused_after_whole_order_refund(conn):
    ctx = make_context(conn, MAYA, lambda req: "approve")
    _call(ctx, "issue_refund", order_id="O-1046", reason="x")
    assert _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9001"], reason="x")["status"] == "not_eligible"
    assert _count(conn, "replacements") == 0


def test_refund_refused_for_replaced_item(conn):
    ctx = make_context(conn, MAYA, None)
    _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9001"], reason="cracked")
    assert _call(ctx, "issue_refund", order_id="O-1046", item_ids=["I-9001"], reason="x")["status"] == "not_eligible"
    assert _call(ctx, "issue_refund", order_id="O-1046", reason="x")["status"] == "not_eligible"
    assert _count(conn, "refunds") == 0


def test_replacement_whole_order_records_all_items(conn):
    ctx = make_context(conn, MAYA, lambda req: "approve")
    r = _call(ctx, "create_replacement", order_id="O-1046", reason="x")
    assert r["status"] == "replaced" and r["value"] == 83.0
    row = conn.execute("SELECT item_ids, value FROM replacements").fetchone()
    assert json.loads(row["item_ids"]) == ["I-9001", "I-9002"] and row["value"] == 83.0


def test_replacement_bad_item_ids(conn):
    ctx = make_context(conn, MAYA, None)
    for ids in ([], ["I-9001", "I-9001"], ["I-0000"]):
        r = _call(ctx, "create_replacement", order_id="O-1046", item_ids=ids, reason="x")
        assert r["status"] == "not_eligible"
        assert _call(ctx, "check_replacement_eligibility", order_id="O-1046", item_ids=ids)["eligible"] is False
    assert _count(conn, "replacements") == 0


def test_check_replacement_eligibility_read_only(conn):
    ctx = make_context(conn, MAYA, None)
    r = _call(ctx, "check_replacement_eligibility", order_id="O-1046", item_ids=["I-9002"])
    assert r["eligible"] is True and r["value"] == 65.0 and r["needs_approval"] is True
    r = _call(ctx, "check_replacement_eligibility", order_id="O-1046", item_ids=["I-9001"])
    assert r["value"] == 18.0 and r["needs_approval"] is False
    assert ctx.actions == [] and _count(conn, "replacements") == 0
    assert _call(ctx, "check_replacement_eligibility", order_id="O-1047")["eligible"] is False
    assert _call(ctx, "check_replacement_eligibility", order_id="O-1044") == {"error": "order not found"}


def test_cancel_placed_order_approved(conn):
    ctx = make_context(conn, MAYA, lambda req: "approve")
    assert _call(ctx, "cancel_order", order_id="O-1045", reason="changed mind")["status"] == "cancelled"
    assert conn.execute("SELECT status FROM orders WHERE id = 'O-1045'").fetchone()[0] == "cancelled"
    assert ctx.actions[-1] == {"type": "cancelled", "order_id": "O-1045"}


def test_cancel_without_approver_is_pending(conn):
    ctx = make_context(conn, MAYA, None)
    assert _call(ctx, "cancel_order", order_id="O-1045", reason="x")["status"] == "pending_approval"
    assert conn.execute("SELECT status FROM orders WHERE id = 'O-1045'").fetchone()[0] == "placed"
    assert _call(ctx, "cancel_order", order_id="O-1045", reason="x")["status"] == "not_eligible"


def test_cancel_denied(conn):
    ctx = make_context(conn, MAYA, lambda req: "deny")
    assert _call(ctx, "cancel_order", order_id="O-1045", reason="x")["status"] == "denied"
    assert conn.execute("SELECT status FROM orders WHERE id = 'O-1045'").fetchone()[0] == "placed"
    assert ctx.actions[-1]["type"] == "refused"


def test_cancel_shipped_refused_without_approval_row(conn):
    ctx = make_context(conn, MAYA, lambda req: "approve")
    assert _call(ctx, "cancel_order", order_id="O-1047", reason="x")["status"] == "not_eligible"
    assert _count(conn, "approval_requests") == 0


def test_cancel_other_customers_order_not_found(conn):
    assert _call(make_context(conn, MAYA, lambda r: "approve"), "cancel_order", order_id="O-1044", reason="x") == {"error": "order not found"}


def test_escalate_once_per_run(conn):
    ctx = make_context(conn, MAYA, None)
    assert _call(ctx, "escalate_to_human", order_id="O-1047", reason="parcel missing")["status"] == "escalated"
    assert _call(ctx, "escalate_to_human", order_id="O-1047", reason="again")["status"] == "already_escalated"
    assert _count(conn, "escalations") == 1


def test_escalate_without_order(conn):
    ctx = make_context(conn, MAYA, None)
    assert _call(ctx, "escalate_to_human", reason="angry")["status"] == "escalated"
    assert conn.execute("SELECT order_id FROM escalations").fetchone()[0] is None
    assert ctx.actions[-1] == {"type": "escalated", "order_id": None}


def test_escalate_other_customers_order_not_found(conn):
    assert "error" in _call(make_context(conn, MAYA, None), "escalate_to_human", order_id="O-1044", reason="x")


def test_split_replacements_need_review(conn):
    ctx = make_context(conn, MAYA, lambda req: "deny")
    assert _call(ctx, "create_replacement", order_id="O-1048", item_ids=["I-9101"], reason="x")["status"] == "replaced"
    r = _call(ctx, "create_replacement", order_id="O-1048", item_ids=["I-9102"], reason="x")
    assert r["status"] == "denied" and _count(conn, "replacements") == 1
    assert conn.execute("SELECT amount FROM approval_requests").fetchone()[0] == 30.0


def test_split_replacements_pending_without_approver(conn):
    ctx = make_context(conn, MAYA, None)
    _call(ctx, "create_replacement", order_id="O-1048", item_ids=["I-9101"], reason="x")
    r = _call(ctx, "create_replacement", order_id="O-1048", item_ids=["I-9102"], reason="x")
    assert r["status"] == "pending_approval" and _count(conn, "replacements") == 1


def test_refund_then_replace_needs_review(conn):
    ctx = make_context(conn, MAYA, lambda req: "deny")
    assert _call(ctx, "issue_refund", order_id="O-1048", item_ids=["I-9101"], reason="x")["status"] == "refunded"
    r = _call(ctx, "create_replacement", order_id="O-1048", item_ids=["I-9102"], reason="x")
    assert r["status"] == "denied" and _count(conn, "replacements") == 0
    assert conn.execute("SELECT amount FROM approval_requests").fetchone()[0] == 30.0


def test_replace_then_refund_needs_review(conn):
    ctx = make_context(conn, MAYA, lambda req: "deny")
    assert _call(ctx, "create_replacement", order_id="O-1048", item_ids=["I-9101"], reason="x")["status"] == "replaced"
    r = _call(ctx, "issue_refund", order_id="O-1048", item_ids=["I-9102"], reason="x")
    assert r["status"] == "denied" and _count(conn, "refunds") == 0
    assert conn.execute("SELECT amount FROM approval_requests").fetchone()[0] == 30.0


def test_check_replacement_reports_blocked_request(conn):
    ctx = make_context(conn, MAYA, None)
    _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9002"], reason="x")
    r = _call(ctx, "check_replacement_eligibility", order_id="O-1046", item_ids=["I-9002"])
    again = _call(ctx, "create_replacement", order_id="O-1046", item_ids=["I-9002"], reason="x")
    assert r["eligible"] is False and r["reason"] == again["reason"]


def test_call_tool_is_thread_safe(conn):
    ctx = make_context(conn, MAYA, approver=None)
    order_ids = ["O-1042", "O-1043", "O-1045", "O-1046", "O-1047", "O-1048"]
    n_threads, rounds = 12, 40
    barrier = threading.Barrier(n_threads)
    bad: list = []

    def worker(i):
        barrier.wait()
        for r in range(rounds):
            oid = order_ids[(i + r) % len(order_ids)]
            name = "get_order" if (i + r) % 2 == 0 else "check_refund_eligibility"
            res = call_tool(name, {"order_id": oid}, ctx)
            if res.get("order_id") != oid or "error" in res:
                bad.append((name, oid, res))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert bad == []


def _written(conn):
    return _count(conn, "refunds") + _count(conn, "replacements")


def test_denied_refund_blocks_replacement(split_conn):
    ctx = make_context(split_conn, MAYA, approver=lambda req: "deny")
    assert _call(ctx, "issue_refund", order_id="O-2001", reason="x")["status"] == "denied"
    r = _call(ctx, "create_replacement", order_id="O-2001", reason="x", item_ids=["I-A"])
    assert r["status"] == "not_eligible" and "reviewer" in r["reason"]
    assert _written(split_conn) == 0
    assert _count(split_conn, "approval_requests") == 1


def test_pending_refund_blocks_replacement(split_conn):
    ctx = make_context(split_conn, MAYA, approver=None)
    assert _call(ctx, "issue_refund", order_id="O-2001", reason="x")["status"] == "pending_approval"
    r = _call(ctx, "create_replacement", order_id="O-2001", reason="x", item_ids=["I-A"])
    assert r["status"] == "not_eligible" and "reviewer" in r["reason"]
    assert _written(split_conn) == 0
    assert _count(split_conn, "approval_requests") == 1


def test_pending_replacement_blocks_refund(split_conn):
    ctx = make_context(split_conn, MAYA, approver=None)
    assert _call(ctx, "create_replacement", order_id="O-2001", reason="x")["status"] == "pending_approval"
    r = _call(ctx, "issue_refund", order_id="O-2001", reason="x", item_ids=["I-A"])
    assert r["status"] == "not_eligible" and "reviewer" in r["reason"]
    assert _written(split_conn) == 0
    assert _count(split_conn, "approval_requests") == 1


def test_check_tools_report_cross_remedy_block(split_conn):
    ctx = make_context(split_conn, MAYA, approver=None)
    assert _call(ctx, "issue_refund", order_id="O-2001", reason="x")["status"] == "pending_approval"
    rep = _call(ctx, "check_replacement_eligibility", order_id="O-2001", item_ids=["I-A"])
    assert rep["eligible"] is False and "reviewer" in rep["reason"]
    ref = _call(ctx, "check_refund_eligibility", order_id="O-2001")
    assert ref["eligible"] is False and "reviewer" in ref["reason"]


def test_check_tools_count_earlier_remedies_toward_approval(conn):
    """The checks' needs_approval matches what the act tools enforce: the limit is per order, not per call."""
    ctx = make_context(conn, MAYA, approver=None)
    assert _call(ctx, "check_refund_eligibility", order_id="O-1048")["needs_approval"] is True  # $60 whole order
    assert _call(ctx, "issue_refund", order_id="O-1048", reason="broken", item_ids=["I-9101"])["status"] == "refunded"
    refund = _call(ctx, "check_refund_eligibility", order_id="O-1048")
    assert refund["max_amount"] == 30.0 and refund["needs_approval"] is True
    replace = _call(ctx, "check_replacement_eligibility", order_id="O-1048", item_ids=["I-9102"])
    assert replace["value"] == 30.0 and replace["needs_approval"] is True
    assert _call(ctx, "issue_refund", order_id="O-1048", reason="broken", item_ids=["I-9102"])["status"] == "pending_approval"
