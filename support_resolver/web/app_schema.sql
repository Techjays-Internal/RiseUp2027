CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    customer_id TEXT,
    customer_email TEXT,
    state TEXT CHECK (state IN ('active','awaiting_approval','resolved','closed')),
    busy INTEGER DEFAULT 0,
    turns INTEGER DEFAULT 0,
    thread_id TEXT,
    created_at TEXT,
    last_customer_at TEXT,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    session_id TEXT,
    role TEXT CHECK (role IN ('customer','agent','system')),
    text TEXT,
    run_id TEXT NULL,
    paused_run_id TEXT NULL,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY,
    session_id TEXT,
    run_id TEXT,
    thread_id TEXT,
    approval_id INTEGER,
    interrupt_id TEXT,
    payload TEXT,
    status TEXT CHECK (status IN ('pending','approved','denied')),
    note TEXT NULL,
    created_at TEXT,
    decided_at TEXT NULL
);

-- Escalations routed to a person. The store keeps its own escalations row (store_escalation_id);
-- this table links it to the chat it came from and tracks whether a team member has handled it.
CREATE TABLE IF NOT EXISTS escalations (
    id INTEGER PRIMARY KEY,
    store_escalation_id INTEGER UNIQUE,
    session_id TEXT NULL,
    run_id TEXT NULL,
    order_id TEXT NULL,
    reason TEXT,
    status TEXT CHECK (status IN ('open','handled')) DEFAULT 'open',
    note TEXT NULL,
    created_at TEXT,
    handled_at TEXT NULL
);
