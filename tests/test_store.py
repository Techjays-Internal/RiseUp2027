from datetime import timedelta

from support_resolver.store import TODAY
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db


def _rows(path, sql):
    conn = connect(path)
    try:
        return [tuple(r) for r in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def test_seed_is_deterministic(tmp_path):
    a = build_db(tmp_path / "a.db")
    b = build_db(tmp_path / "b.db")
    q = "SELECT * FROM orders ORDER BY id"
    assert _rows(a, q) == _rows(b, q)
    q_items = "SELECT * FROM order_items ORDER BY id"
    assert _rows(a, q_items) == _rows(b, q_items)


def test_seed_counts(tmp_path):
    p = build_db(tmp_path / "s.db")
    assert _rows(p, "SELECT COUNT(*) FROM customers") == [(30,)]
    assert _rows(p, "SELECT COUNT(*) FROM orders") == [(100,)]
    no_items = _rows(
        p, "SELECT o.id FROM orders o LEFT JOIN order_items i ON i.order_id = o.id WHERE i.id IS NULL"
    )
    assert no_items == []
    mismatched = _rows(
        p,
        """SELECT o.id FROM orders o JOIN order_items i ON i.order_id = o.id
           GROUP BY o.id HAVING ROUND(SUM(i.price * i.qty), 2) != ROUND(o.total, 2)""",
    )
    assert mismatched == []
    emails = _rows(p, "SELECT email FROM customers")
    assert all(e.endswith("@example.com") for (e,) in emails)


def test_override_order_replaces_and_creates_customer(tmp_path):
    overrides = {
        "orders": [
            {
                "id": "O-1042",
                "customer_email": "maya.k@example.com",
                "status": "delivered",
                "delivered_days_ago": 5,
                "total": 24.99,
            }
        ]
    }
    p = build_db(tmp_path / "o.db", overrides)
    conn = connect(p)
    order = conn.execute(
        "SELECT o.*, c.email FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id = 'O-1042'"
    ).fetchone()
    assert order["email"] == "maya.k@example.com"
    assert order["status"] == "delivered"
    assert order["delivered_date"] == (TODAY - timedelta(days=5)).isoformat()
    items = conn.execute("SELECT price, qty FROM order_items WHERE order_id = 'O-1042'").fetchall()
    assert [tuple(i) for i in items] == [(24.99, 1)]
    assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 100
    conn.close()


def test_snapshot_shape(tmp_path):
    from support_resolver.store.snapshot import snapshot

    overrides = {
        "orders": [{"id": "O-1042", "customer_email": "maya.k@example.com", "status": "delivered",
                    "delivered_days_ago": 5, "total": 24.99}],
        "refunds": [{"order_id": "O-1042", "amount": 5.0, "item_ids": None, "days_ago": 2}],
    }
    conn = connect(build_db(tmp_path / "snap.db", overrides))
    try:
        snap = snapshot(conn)
    finally:
        conn.close()
    assert set(snap) == {"refunds", "replacements", "escalations", "approval_requests", "orders"}
    assert len(snap["refunds"]) == 1
    assert snap["refunds"][0]["order_id"] == "O-1042" and snap["refunds"][0]["item_ids"] is None
    assert snap["orders"]["O-1042"] == "delivered"


def test_override_sets_delivery_note(tmp_path):
    conn = connect(build_db(tmp_path / "s.db", {"orders": [{"id": "O-1900", "customer_email": "maya.k@example.com",
        "status": "delivered", "total": 20.0, "delivery_note": "Leave at door"}]}))
    assert conn.execute("SELECT delivery_note FROM orders WHERE id='O-1900'").fetchone()[0] == "Leave at door"
