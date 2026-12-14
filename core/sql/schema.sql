-- Telltale storage schema (DuckDB). Source: LLD "Data model".
-- Idempotent: every statement uses IF NOT EXISTS. Ingest (M03) is the only writer.
-- Additive changes from later modules go in server/storage migrations (M03-T01).

CREATE TABLE IF NOT EXISTS scans (
    scan_id          VARCHAR PRIMARY KEY,
    repo_id          VARCHAR NOT NULL,
    commit_sha       VARCHAR NOT NULL,
    type             VARCHAR NOT NULL CHECK (type IN ('full', 'diff', 'targeted')),
    status           VARCHAR NOT NULL
                     CHECK (status IN ('running', 'succeeded', 'failed', 'needs_human', 'no_change')),
    branch           VARCHAR,
    started_at       TIMESTAMPTZ NOT NULL,
    finished_at      TIMESTAMPTZ,
    coverage_before  DOUBLE,
    coverage_after   DOUBLE,
    report_json      JSON
);

CREATE TABLE IF NOT EXISTS endpoints (
    endpoint_id      VARCHAR PRIMARY KEY,
    repo_id          VARCHAR NOT NULL,
    name             VARCHAR NOT NULL,
    description      VARCHAR DEFAULT '',
    position         VARCHAR NOT NULL CHECK (position IN ('inlet', 'outlet', 'junction')),
    kind             VARCHAR NOT NULL
                     CHECK (kind IN ('llm', 'tool', 'shell', 'file', 'network', 'handoff')),
    file             VARCHAR,
    symbol           VARCHAR,
    layer            VARCHAR CHECK (layer IN ('L0', 'L1', 'L2', 'L3', 'L4')),
    data_categories  VARCHAR[] DEFAULT [],
    sensor_profile   VARCHAR[] DEFAULT [],
    name_source      VARCHAR DEFAULT 'rule'
                     CHECK (name_source IN ('llm', 'rule', 'human', 'runtime')),
    name_locked      BOOLEAN DEFAULT FALSE,
    name_confidence  DOUBLE,
    name_model       VARCHAR,
    code_hash        VARCHAR,
    status           VARCHAR DEFAULT 'active'
                     CHECK (status IN ('active', 'removed', 'provisional', 'unfitted')),
    first_seen_scan  VARCHAR,
    named_at         TIMESTAMPTZ,
    calls            BIGINT DEFAULT 0
);

CREATE TABLE IF NOT EXISTS endpoint_name_history (
    endpoint_id      VARCHAR NOT NULL,
    old_name         VARCHAR,
    new_name         VARCHAR NOT NULL,
    source           VARCHAR NOT NULL,
    commit_sha       VARCHAR,
    changed_at       TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id       VARCHAR PRIMARY KEY,
    source           VARCHAR NOT NULL,
    repo_id          VARCHAR,
    agent            VARCHAR,
    started_at       TIMESTAMPTZ NOT NULL,
    ended_at         TIMESTAMPTZ,
    calls            BIGINT DEFAULT 0,
    input_tokens     BIGINT DEFAULT 0,
    output_tokens    BIGINT DEFAULT 0,
    cache_tokens     BIGINT DEFAULT 0,
    cost_usd         DOUBLE
);

CREATE TABLE IF NOT EXISTS spans (
    span_id          VARCHAR PRIMARY KEY,
    trace_id         VARCHAR NOT NULL,
    parent_span_id   VARCHAR,
    session_id       VARCHAR NOT NULL,
    endpoint_id      VARCHAR,
    event_type       VARCHAR NOT NULL
                     CHECK (event_type IN ('llm_call', 'tool_call', 'tool_result', 'shell',
                                           'file_write', 'file_read', 'network', 'handoff',
                                           'user_input')),
    name             VARCHAR,
    provider         VARCHAR,
    model            VARCHAR,
    tool_name        VARCHAR,
    capture_layer    VARCHAR,
    input_tokens     BIGINT,
    output_tokens    BIGINT,
    cache_read       BIGINT,
    cache_write      BIGINT,
    latency_ms       DOUBLE,
    status           VARCHAR DEFAULT 'ok' CHECK (status IN ('ok', 'error')),
    loop_step        INTEGER,
    commit_sha       VARCHAR,
    payload_hash     VARCHAR,
    started_at       TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS payloads (
    payload_hash     VARCHAR PRIMARY KEY,
    input_redacted   VARCHAR,
    output_redacted  VARCHAR,
    size_bytes       BIGINT DEFAULT 0,
    truncated        BOOLEAN DEFAULT FALSE,
    file_ref         VARCHAR,
    expires_at       TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS readings (
    reading_id       VARCHAR PRIMARY KEY,
    span_id          VARCHAR NOT NULL,
    session_id       VARCHAR NOT NULL,
    endpoint_id      VARCHAR,
    sensor           VARCHAR NOT NULL,
    sensor_version   VARCHAR NOT NULL,
    label            VARCHAR NOT NULL,
    value            DOUBLE,
    severity         VARCHAR NOT NULL CHECK (severity IN ('info', 'low', 'medium', 'high')),
    confidence       DOUBLE NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    evidence_field   VARCHAR,
    evidence_start   INTEGER,
    evidence_end     INTEGER,
    evidence_excerpt VARCHAR,
    linked_span_id   VARCHAR,
    model_version    VARCHAR,
    fallback         BOOLEAN DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS findings (
    finding_id       VARCHAR PRIMARY KEY,
    sensor           VARCHAR NOT NULL,
    label            VARCHAR NOT NULL,
    group_key        VARCHAR NOT NULL,
    session_id       VARCHAR NOT NULL,
    endpoint_id      VARCHAR,
    severity         VARCHAR NOT NULL CHECK (severity IN ('info', 'low', 'medium', 'high')),
    confidence       DOUBLE NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    state            VARCHAR NOT NULL DEFAULT 'needs_review'
                     CHECK (state IN ('needs_review', 'suspicious', 'confirmed', 'false_positive')),
    occurrences      INTEGER NOT NULL DEFAULT 1,
    first_reading    VARCHAR,
    last_reading     VARCHAR,
    text_json        JSON,
    step             INTEGER,
    linked_span_id   VARCHAR,
    verdict          VARCHAR CHECK (verdict IN ('confirmed', 'false_positive')),
    verdict_by       VARCHAR,
    verdict_at       TIMESTAMPTZ,
    verdict_note     VARCHAR,
    created_at       TIMESTAMPTZ,
    updated_at       TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS findings_group ON findings (session_id, group_key);

CREATE TABLE IF NOT EXISTS demo_jobs (
    job_id           VARCHAR PRIMARY KEY,
    target           VARCHAR NOT NULL,
    action           VARCHAR NOT NULL CHECK (action IN ('instrument', 'run', 'all')),
    mode             VARCHAR NOT NULL CHECK (mode IN ('replay', 'live')),
    status           VARCHAR NOT NULL
                     CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    steps            JSON,
    session_id       VARCHAR,
    created_at       TIMESTAMPTZ NOT NULL,
    started_at       TIMESTAMPTZ,
    finished_at      TIMESTAMPTZ,
    error            VARCHAR
);
