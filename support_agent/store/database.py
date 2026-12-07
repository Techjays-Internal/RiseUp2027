"""SQLite store: customers, products, orders, shipments, payments, the evidence on file for disputed
deliveries, and the actions the agent takes."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 6  # bump when SCHEMA changes: ensure_db re-seeds an older store

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('electronics', 'clothing', 'home')),
    price INTEGER NOT NULL,
    in_stock INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    sku TEXT NOT NULL REFERENCES products(sku),
    amount INTEGER NOT NULL,
    placed_on TEXT NOT NULL,
    delivered_on TEXT,                          -- NULL until delivered
    opened INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'delivered'
        CHECK (status IN ('placed', 'packed', 'shipped', 'delivered', 'cancelled')),
    payment_method TEXT NOT NULL DEFAULT 'prepaid' CHECK (payment_method IN ('prepaid', 'cod')),
    ship_address TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS shipments (
    order_id TEXT PRIMARY KEY REFERENCES orders(id),
    courier TEXT NOT NULL,
    tracking_no TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('in_transit', 'out_for_delivery', 'delivered')),
    shipped_on TEXT NOT NULL,
    eta TEXT NOT NULL,
    last_event TEXT NOT NULL,
    last_event_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL REFERENCES orders(id),
    amount INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('captured', 'failed')),
    method TEXT NOT NULL,
    reference TEXT NOT NULL,
    created_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,                       -- the conversation that took the action
    skill TEXT NOT NULL DEFAULT '',
    customer_id TEXT REFERENCES customers(id),  -- NULL: handoff before verification
    order_id TEXT REFERENCES orders(id),        -- NULL: request not about an order
    action TEXT NOT NULL,                       -- each skill's tool schema validates its actions
    status TEXT NOT NULL DEFAULT 'done'
        CHECK (status IN ('done', 'pending_approval', 'approved', 'rejected')),
    amount INTEGER NOT NULL DEFAULT 0,
    resolves INTEGER NOT NULL DEFAULT 1,        -- 1: closes the order (one per order); 0: e.g. address change
    reason TEXT NOT NULL,
    rule_ids TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    decided_at TEXT,                            -- human approval (P2): when, who, why
    decided_by TEXT,
    decision_note TEXT,
    policy_version TEXT NOT NULL DEFAULT ''     -- policy_values.toml version that decided it
);
-- One resolution per order, enforced here and not only by a check before the insert: two conversations
-- can both pass guards.existing_resolution, but only one insert gets through.
CREATE UNIQUE INDEX IF NOT EXISTS one_resolution_per_order
    ON actions(order_id) WHERE resolves = 1 AND order_id IS NOT NULL;
-- Billing's once-per-order corrections don't close the order (resolves = 0), so they get their own index.
CREATE UNIQUE INDEX IF NOT EXISTS one_billing_correction_per_order
    ON actions(order_id, action)
    WHERE action IN ('refund_duplicate', 'investigate_payment') AND order_id IS NOT NULL;
-- Evidence on file for a disputed delivery, one row per (order, source). Read by the claims skill.
CREATE TABLE IF NOT EXISTS evidence (
    order_id TEXT NOT NULL REFERENCES orders(id),
    source TEXT NOT NULL,                       -- delivery_proof, courier_scans, claim_history, building_log, ...
    summary TEXT NOT NULL,                      -- one plain sentence the agent can relay
    detail TEXT NOT NULL DEFAULT '{}',          -- JSON: the specifics (GPS distance, receiver, OTP, scan lines, ...)
    supports TEXT NOT NULL CHECK (supports IN ('customer', 'store', 'neutral')),
    hard INTEGER NOT NULL DEFAULT 0,            -- 1: conclusive on its own (e.g. OTP confirmed at the address)
    leads TEXT NOT NULL DEFAULT '[]',           -- JSON list: further sources this result points to
    root INTEGER NOT NULL DEFAULT 1,            -- 1: listed up front; 0: known only once a viewed result leads to it
    fails_first INTEGER NOT NULL DEFAULT 0,     -- 1: the first read in a conversation fails as a temporary outage
    PRIMARY KEY (order_id, source)
);
-- What was read in which conversation (an audit log, not an action). A conversation's investigation state
-- is derived from it, so it survives a restart.
CREATE TABLE IF NOT EXISTS evidence_views (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    order_id TEXT NOT NULL REFERENCES orders(id),
    source TEXT NOT NULL,
    ok INTEGER NOT NULL,                        -- 1: read; 0: the attempt failed (temporary outage)
    viewed_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class Connection(sqlite3.Connection):
    """A connection whose `with` block is one transaction AND closes at the end.

    sqlite3's own `with conn:` commits (or rolls back on an error) but leaves the connection open; every
    tool call then leaked one, and Windows keeps the store file locked while any is open.
    """

    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)  # commit, or roll back if the block raised
        finally:
            self.close()


def connect(db_path: Path) -> Connection:
    """Open the store. Use as `with connect(path) as conn:`; without `with`, the caller must close it."""
    conn = sqlite3.connect(db_path, factory=Connection)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


def schema_version(db_path: Path) -> int:
    conn = sqlite3.connect(db_path)  # closed explicitly: `with` only commits, and Windows locks open files
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
