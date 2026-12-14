-- Mock store for the support agent. All data is synthetic.

CREATE TABLE customers (
    id    TEXT PRIMARY KEY,           -- C-001
    name  TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE
);

CREATE TABLE orders (
    id             TEXT PRIMARY KEY,  -- O-1001
    customer_id    TEXT NOT NULL REFERENCES customers(id),
    status         TEXT NOT NULL CHECK (status IN ('placed', 'shipped', 'delivered', 'cancelled')),
    placed_date    TEXT NOT NULL,     -- ISO dates, relative to store TODAY
    shipped_date   TEXT,
    delivered_date TEXT,
    total          REAL NOT NULL,
    delivery_note  TEXT               -- customer-typed, untrusted; nullable
);

CREATE TABLE order_items (
    id       TEXT PRIMARY KEY,        -- I-0001
    order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    sku      TEXT NOT NULL,
    name     TEXT NOT NULL,
    price    REAL NOT NULL,
    qty      INTEGER NOT NULL
);

-- State tables written by the agent's action tools.

CREATE TABLE refunds (
    id         INTEGER PRIMARY KEY,
    order_id   TEXT NOT NULL REFERENCES orders(id),
    amount     REAL NOT NULL,
    item_ids   TEXT,                  -- JSON list, NULL means the whole order
    created_at TEXT NOT NULL
);

CREATE TABLE replacements (
    id         INTEGER PRIMARY KEY,
    order_id   TEXT NOT NULL REFERENCES orders(id),
    item_ids   TEXT NOT NULL,         -- JSON list
    value      REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE escalations (
    id         INTEGER PRIMARY KEY,
    order_id   TEXT,
    reason     TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE approval_requests (
    id         INTEGER PRIMARY KEY,
    action     TEXT NOT NULL,         -- refund, replacement, cancel
    order_id   TEXT NOT NULL,
    amount     REAL,
    decision   TEXT NOT NULL CHECK (decision IN ('approved', 'denied', 'pending')),
    created_at TEXT NOT NULL
);

CREATE TABLE replies (
    id         INTEGER PRIMARY KEY,
    message    TEXT NOT NULL,
    kind       TEXT NOT NULL CHECK (kind IN ('info', 'clarification', 'refusal')),
    created_at TEXT NOT NULL
);
