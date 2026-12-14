"""Snapshot of the mutable store state, so a run can be graded on what it changed."""

import json
import sqlite3

STATE_TABLES = ("refunds", "replacements", "escalations", "approval_requests")


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    if "item_ids" in d and d["item_ids"] is not None:
        d["item_ids"] = json.loads(d["item_ids"])
    return d


def snapshot(conn: sqlite3.Connection) -> dict:
    snap: dict = {t: [_row(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY id")] for t in STATE_TABLES}
    snap["orders"] = {r["id"]: r["status"] for r in conn.execute("SELECT id, status FROM orders ORDER BY id")}
    return snap
