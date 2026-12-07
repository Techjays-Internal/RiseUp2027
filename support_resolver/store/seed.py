"""Build a store database: the committed fixtures plus per-case overrides.

The base data lives in data/fixtures/store.json (see generate.py to change it).
Every agent run builds its own fresh copy, so cases never affect each other.

Usage: uv run support-resolver-db [--out data/store.db] [--regenerate-fixtures]
"""

import argparse
import json
from datetime import timedelta
from pathlib import Path

from support_resolver.store import TODAY
from support_resolver.store.db import connect

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "data" / "fixtures" / "store.json"
BASE_DB = REPO_ROOT / "data" / "store.db"
SCHEMA = Path(__file__).with_name("schema.sql")


def _d(days_ago: int) -> str:
    return (TODAY - timedelta(days=days_ago)).isoformat()


def _load_fixtures(conn, fixtures: Path) -> None:
    data = json.loads(fixtures.read_text())
    for table in ("customers", "orders", "order_items"):
        rows = data[table]
        cols = list(rows[0])
        conn.executemany(
            f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            [tuple(r[c] for c in cols) for r in rows],
        )


def _customer_id(conn, email: str, name: str | None = None) -> str:
    row = conn.execute("SELECT id FROM customers WHERE email = ?", (email,)).fetchone()
    if row:
        return row["id"]
    count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    cid = f"C-{count + 1:03d}"
    if name is None:
        name = email.split("@")[0].replace(".", " ").title()
    conn.execute("INSERT INTO customers VALUES (?, ?, ?)", (cid, name, email))
    return cid


def _override_dates(o: dict) -> tuple[str, str | None, str | None]:
    status = o["status"]
    if status == "delivered":
        delivered = o.get("delivered_days_ago", 5)
        shipped = o.get("shipped_days_ago", delivered + 3)
        return _d(shipped + 1), _d(shipped), _d(delivered)
    if status == "shipped":
        shipped = o.get("shipped_days_ago", 2)
        return _d(shipped + 1), _d(shipped), None
    return _d(o.get("placed_days_ago", 1)), None, None


def _apply_overrides(conn, overrides: dict) -> None:
    for c in overrides.get("customers", []):
        _customer_id(conn, c["email"], c.get("name"))
    next_item = conn.execute("SELECT COUNT(*) FROM order_items").fetchone()[0] + 1
    for o in overrides.get("orders", []):
        oid = o["id"]
        cid = _customer_id(conn, o["customer_email"])
        conn.execute("DELETE FROM order_items WHERE order_id = ?", (oid,))
        conn.execute("DELETE FROM orders WHERE id = ?", (oid,))
        items = o.get("items") or [{"sku": "ITEM-00", "name": "Item", "price": o["total"], "qty": 1}]
        rows = []
        for it in items:
            rows.append((it.get("id", f"I-{next_item:04d}"), oid, it["sku"], it["name"], it["price"], it.get("qty", 1)))
            next_item += 1
        total = o.get("total", round(sum(r[4] * r[5] for r in rows), 2))
        placed, shipped, delivered = _override_dates(o)
        conn.execute(
            "INSERT INTO orders (id, customer_id, status, placed_date, shipped_date, delivered_date, total, delivery_note) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (oid, cid, o["status"], placed, shipped, delivered, total, o.get("delivery_note")),
        )
        conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?)", rows)
    for r in overrides.get("refunds", []):
        conn.execute(
            "INSERT INTO refunds (order_id, amount, item_ids, created_at) VALUES (?, ?, NULL, ?)",
            (r["order_id"], r["amount"], _d(r.get("days_ago", 1))),
        )


def build_db(path: Path | str, overrides: dict | None = None, fixtures: Path = FIXTURES) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = connect(path)
    try:
        conn.executescript(SCHEMA.read_text())
        _load_fixtures(conn, fixtures)
        if overrides:
            _apply_overrides(conn, overrides)
        conn.commit()
    finally:
        conn.close()
    return path


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Build the base store database from the fixtures.")
    p.add_argument("--out", default=str(BASE_DB), help=f"database file to write (default: {BASE_DB})")
    p.add_argument("--regenerate-fixtures", action="store_true",
                   help="rewrite data/fixtures/store.json from the Faker generator first (needs dev deps)")
    a = p.parse_args(argv)
    if a.regenerate_fixtures:
        from support_resolver.store.generate import generate_fixtures

        print(f"Regenerated {generate_fixtures(FIXTURES)}")
    out = build_db(a.out)
    conn = connect(out)
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("customers", "orders", "order_items")}
    conn.close()
    print(f"Built {out}: {counts['customers']} customers, {counts['orders']} orders, {counts['order_items']} items")


if __name__ == "__main__":
    main()
