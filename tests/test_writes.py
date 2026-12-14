"""Store writes: connections close, a tool's order change and its action are one transaction, one
resolution per order and one approval decision are enforced by the database, policy version recorded."""

import sqlite3

import pytest

from support_agent import policy_values
from support_agent.skills.billing import tools as billing_tools
from support_agent.skills.cancel_modify import tools as cancel_tools
from support_agent.skills.delivery import tools as delivery_tools
from support_agent.skills.returns import tools as returns_tools
from support_agent.store import approvals, database
from support_agent.store.database import connect
from support_agent.tools import call_tool, guards

from .conftest import EMILY

JAMES = {"email": "james.walker@example.com", "phone_last4": "3344"}
JESSICA = {"email": "jessica.turner@example.com", "phone_last4": "7093"}
DANIEL = {"email": "daniel.hughes@example.com", "phone_last4": "9038"}
OLIVIA = {"email": "olivia.parker@example.com", "phone_last4": "4210"}


def rows(session, sql, *params):
    with connect(session.db_path) as conn:
        return [dict(r) for r in conn.execute(sql, params)]


def order_status(session, oid):
    return rows(session, "SELECT status FROM orders WHERE id = ?", oid)[0]["status"]


def no_check(monkeypatch, module):
    """Simulate the race: this conversation's 'already resolved?' check ran before the other one's insert."""
    monkeypatch.setattr(module, "existing_resolution", lambda s, oid: None)


# --- connections ---

def test_with_block_commits_and_closes(settings):
    with connect(settings.db_path) as conn:
        conn.execute("UPDATE orders SET opened = 1 WHERE id = 'A1002'")
    with pytest.raises(sqlite3.ProgrammingError):  # closed, not just committed
        conn.execute("SELECT 1")
    with connect(settings.db_path) as conn:
        assert conn.execute("SELECT opened FROM orders WHERE id = 'A1002'").fetchone()[0] == 1


def test_with_block_rolls_back_and_closes_on_error(settings):
    with pytest.raises(ZeroDivisionError):
        with connect(settings.db_path) as conn:
            conn.execute("UPDATE orders SET status = 'cancelled' WHERE id = 'A1010'")
            1 / 0
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")
    with connect(settings.db_path) as check:
        assert check.execute("SELECT status FROM orders WHERE id = 'A1010'").fetchone()[0] == "placed"


def test_every_connection_a_tool_opens_is_closed(session, monkeypatch):
    opened = []
    real = sqlite3.connect

    def counting(*args, **kwargs):
        conn = real(*args, **kwargs)
        opened.append(conn)  # kept alive here, so garbage collection can't close it for us
        return conn

    monkeypatch.setattr(database.sqlite3, "connect", counting)
    call_tool(session, "verify_customer", JAMES)
    call_tool(session, "get_order", {"order_id": "A1010"})
    call_tool(session, "change_address", {"order_id": "A1010", "new_address": "27 Rose Garden Road, Kochi 682024"})
    call_tool(session, "cancel_order", {"order_id": "A1010"})
    call_tool(session, "get_payments", {"order_id": "A1010"})
    call_tool(session, "get_shipment", {"order_id": "A1011"})
    call_tool(session, "escalate", {"topic": "phone", "summary": "Update phone number."})
    approvals.list_approvals(session.db_path)
    assert len(opened) >= 8
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")
    session.db_path.rename(session.db_path.with_suffix(".moved"))  # Windows: fails while any handle is open


# --- one transaction per write tool ---

def failing_after_insert(*args, **kwargs):
    guards.record_action(*args, **kwargs)  # the insert happens in the tool's transaction...
    raise RuntimeError("disk full")        # ...and then the write fails before commit


def test_cancel_is_all_or_nothing(session, monkeypatch):
    call_tool(session, "verify_customer", JAMES)
    monkeypatch.setattr(cancel_tools, "record_action", failing_after_insert)
    r = call_tool(session, "cancel_order", {"order_id": "A1010"})
    assert not r["ok"]
    assert order_status(session, "A1010") == "placed"  # not a cancelled order with no action and no refund
    assert rows(session, "SELECT id FROM actions WHERE order_id = 'A1010'") == []
    monkeypatch.undo()
    assert call_tool(session, "cancel_order", {"order_id": "A1010"})["action"] == "cancel"  # still possible
    assert order_status(session, "A1010") == "cancelled"


def test_change_address_is_all_or_nothing(session, monkeypatch):
    call_tool(session, "verify_customer", JAMES)
    before = rows(session, "SELECT ship_address FROM orders WHERE id = 'A1010'")
    monkeypatch.setattr(cancel_tools, "record_action", failing_after_insert)
    r = call_tool(session, "change_address", {"order_id": "A1010", "new_address": "27 Rose Garden Road, Kochi 682024"})
    assert not r["ok"]
    assert rows(session, "SELECT ship_address FROM orders WHERE id = 'A1010'") == before
    assert rows(session, "SELECT id FROM actions WHERE order_id = 'A1010'") == []


# --- one resolution per order, in the database ---

def test_index_rejects_a_second_resolution(session):
    call_tool(session, "verify_customer", EMILY)
    guards.record_action(session, skill="returns", action="exchange", reason="defective", rule_ids=["R4"],
                         order_id="A1001")
    with pytest.raises(guards.DuplicateAction):
        guards.record_action(session, skill="returns", action="refund", reason="defective", rule_ids=["R4"],
                             order_id="A1001", amount=2499)
    with pytest.raises(sqlite3.IntegrityError):  # even a writer that skips guards entirely
        with connect(session.db_path) as conn:
            conn.execute("INSERT INTO actions (run_id, order_id, action, reason, rule_ids) "
                         "VALUES ('x', 'A1001', 'refund', 'defective', 'R4')")
    # not closing the order (resolves = 0) and no order at all are still allowed, any number of times
    for _ in range(2):
        guards.record_action(session, skill="cancel_modify", action="change_address", reason="customer_request",
                             rule_ids=["C3"], order_id="A1001", resolves=False)
        guards.record_action(session, skill="", action="escalate", reason="phone", rule_ids=["P4"],
                             order_id=None, note="Update phone number.")
    assert len(rows(session, "SELECT id FROM actions WHERE run_id = ?", session.run_id)) == 5


def test_returns_race_returns_already_resolved(session, monkeypatch):
    call_tool(session, "verify_customer", EMILY)
    args = {"order_id": "A1001", "reason": "defective", "action": "exchange"}
    assert call_tool(session, "resolve_case", args)["action"] == "exchange"
    no_check(monkeypatch, returns_tools)
    r = call_tool(session, "resolve_case", args)
    assert r["ok"] and r["already_resolved"] is True and r["order_id"] == "A1001"
    assert r["action"] == "exchange" and r["status"] == "done" and "nothing new was done" in r["message"]
    assert len(rows(session, "SELECT id FROM actions WHERE order_id = 'A1001'")) == 1


def test_cancel_race_returns_already_resolved_and_leaves_the_order(session, monkeypatch):
    call_tool(session, "verify_customer", JAMES)
    guards.record_action(session, skill="", action="escalate", reason="other", rule_ids=["P4"], order_id="A1010")
    no_check(monkeypatch, cancel_tools)
    r = call_tool(session, "cancel_order", {"order_id": "A1010"})
    assert r["ok"] and r["already_resolved"] is True and r["action"] == "escalate"
    assert order_status(session, "A1010") == "placed"  # the cancellation was rolled back with the insert
    assert [a["action"] for a in rows(session, "SELECT action FROM actions WHERE order_id = 'A1010'")] == ["escalate"]


def test_delivery_race_returns_already_resolved(session, monkeypatch):
    call_tool(session, "verify_customer", JESSICA)
    args = {"order_id": "A1009", "issue": "not_received"}
    assert call_tool(session, "report_delivery_issue", args)["action"] == "investigate_delivery"
    no_check(monkeypatch, delivery_tools)
    r = call_tool(session, "report_delivery_issue", args)
    assert r["ok"] and r["already_resolved"] is True and r["action"] == "investigate_delivery"
    assert len(rows(session, "SELECT id FROM actions WHERE order_id = 'A1009'")) == 1


def test_billing_corrections_are_once_per_order_in_the_database(session, monkeypatch):
    monkeypatch.setattr(billing_tools, "_already", lambda s, oid, action: False)  # the check lost the race
    call_tool(session, "verify_customer", DANIEL)
    dup = {"order_id": "A1015", "issue": "duplicate_charge"}
    assert call_tool(session, "resolve_billing", dup)["action"] == "refund_duplicate"
    r = call_tool(session, "resolve_billing", dup)
    assert not r["ok"] and "already refunded" in r["error"] and r["rule_ids"] == ["B1"]
    assert len(rows(session, "SELECT id FROM actions WHERE order_id = 'A1015'")) == 1

    call_tool(session, "verify_customer", OLIVIA)
    failed = {"order_id": "A1016", "issue": "failed_payment_debited"}
    assert call_tool(session, "resolve_billing", failed)["action"] == "investigate_payment"
    r = call_tool(session, "resolve_billing", failed)
    assert r["ok"] and r["already_resolved"] is True and "already open" in r["message"]
    assert len(rows(session, "SELECT id FROM actions WHERE order_id = 'A1016'")) == 1


def test_seeded_history_has_one_resolution_per_order(session):
    assert rows(session, "SELECT order_id FROM actions WHERE resolves = 1 AND order_id IS NOT NULL "
                         "GROUP BY order_id HAVING count(*) > 1") == []
    names = {r["name"] for r in rows(session, "SELECT name FROM sqlite_master WHERE type = 'index'")}
    assert {"one_resolution_per_order", "one_billing_correction_per_order"} <= names


# --- approvals ---

def test_second_decision_is_a_conflict(settings):
    aid = approvals.list_approvals(settings.db_path)[0]["id"]
    assert approvals.decide(settings.db_path, aid, "approve", "asha")["status"] == "approved"
    with pytest.raises(approvals.ApprovalError) as e:
        approvals.decide(settings.db_path, aid, "reject", "ben")
    assert e.value.status_code == 409
    row = approvals.list_approvals(settings.db_path, "approved")[0]
    assert row["decided_by"] == "asha"  # the first decision stands


def test_two_reviewers_at_once_only_one_decides(settings, monkeypatch):
    """Reviewer B's decision lands between reviewer A's read (still pending) and A's update."""
    aid = approvals.list_approvals(settings.db_path)[0]["id"]
    real = approvals.connect
    raced = []

    class Fetched:
        def __init__(self, found):
            self.found = found

        def fetchone(self):
            return self.found[0] if self.found else None

    class Racing:
        def __init__(self, path):
            self.conn = real(path)

        def __enter__(self):
            self.conn.__enter__()
            return self

        def __exit__(self, *exc):
            return self.conn.__exit__(*exc)

        def execute(self, sql, params=()):
            cur = self.conn.execute(sql, params)
            if sql.lstrip().startswith("SELECT") and not raced:
                found = cur.fetchall()  # A has read 'pending_approval'...
                raced.append(True)
                with real(settings.db_path) as other:  # ...and B decides before A updates
                    other.execute("UPDATE actions SET status = 'rejected', decided_by = 'ben' WHERE id = ?", (aid,))
                return Fetched(found)
            return cur

    monkeypatch.setattr(approvals, "connect", Racing)
    with pytest.raises(approvals.ApprovalError) as e:
        approvals.decide(settings.db_path, aid, "approve", "asha")
    assert e.value.status_code == 409 and "rejected" in str(e.value)
    monkeypatch.undo()
    row = approvals.list_approvals(settings.db_path, "rejected")[0]
    assert row["id"] == aid and row["decided_by"] == "ben"  # A's approval did not overwrite B's decision


# --- policy version ---

def test_policy_version_is_recorded_on_new_actions(session):
    call_tool(session, "verify_customer", EMILY)
    call_tool(session, "resolve_case", {"order_id": "A1001", "reason": "defective", "action": "exchange"})
    call_tool(session, "escalate", {"topic": "phone", "summary": "Update phone number."})
    recorded = rows(session, "SELECT policy_version FROM actions WHERE run_id = ?", session.run_id)
    assert policy_values.version() and recorded == [{"policy_version": policy_values.version()}] * 2
