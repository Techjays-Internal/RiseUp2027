"""SQLite storage. Amounts are stored as whole paise so totals are exact."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    date         TEXT    NOT NULL,
    type         TEXT    NOT NULL CHECK (type IN ('expense', 'income')),
    amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
    category     TEXT    NOT NULL,
    merchant     TEXT,
    note         TEXT,
    source       TEXT    NOT NULL DEFAULT 'chat',
    created_at   TEXT    NOT NULL
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    # Frameworks may run tools on a worker thread; tool calls are kept sequential.
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def to_paise(amount: float) -> int:
    return int(round(amount * 100))


def to_rupees(paise: int) -> float:
    return round(paise / 100, 2)


def insert_transaction(conn, *, date, type, amount, category, merchant=None, note=None, source="chat") -> int:
    cur = conn.execute(
        "INSERT INTO transactions (date, type, amount_paise, category, merchant, note, source, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (date, type, to_paise(amount), category, merchant, note, source, datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()
    return cur.lastrowid


def row_to_dict(row) -> dict:
    return {
        "id": row["id"],
        "date": row["date"],
        "type": row["type"],
        "amount": to_rupees(row["amount_paise"]),
        "category": row["category"],
        "merchant": row["merchant"],
        "note": row["note"],
        "source": row["source"],
    }


def all_transactions(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM transactions ORDER BY date, id").fetchall()
    return [row_to_dict(r) for r in rows]


def summarize(conn, start_date: str, end_date: str, max_rows: int = 15) -> dict:
    """Totals between two ISO dates, inclusive."""
    rows = conn.execute(
        "SELECT * FROM transactions WHERE date >= ? AND date <= ? ORDER BY date, id",
        (start_date, end_date),
    ).fetchall()
    income = expense = 0
    by_category: dict[str, int] = {}
    income_by_category: dict[str, int] = {}
    for r in rows:
        if r["type"] == "expense":
            expense += r["amount_paise"]
            by_category[r["category"]] = by_category.get(r["category"], 0) + r["amount_paise"]
        else:
            income += r["amount_paise"]
            income_by_category[r["category"]] = income_by_category.get(r["category"], 0) + r["amount_paise"]
    ordered = sorted(by_category.items(), key=lambda kv: -kv[1])
    return {
        "start_date": start_date,
        "end_date": end_date,
        "transaction_count": len(rows),
        "total_expense": to_rupees(expense),
        "total_income": to_rupees(income),
        "net": to_rupees(income - expense),
        "expense_by_category": {k: to_rupees(v) for k, v in ordered},
        "income_by_category": {k: to_rupees(v) for k, v in income_by_category.items()},
        "transactions": [row_to_dict(r) for r in rows[-max_rows:]],
        "transactions_truncated": len(rows) > max_rows,
    }


def seed(conn, seed_file: Path) -> int:
    """Load the synthetic transactions. Returns how many rows were inserted."""
    items = json.loads(Path(seed_file).read_text(encoding="utf-8"))
    for item in items:
        insert_transaction(conn, source="seed", **item)
    return len(items)
