-- M03 additions to core/sql/schema.sql (DECISIONS.md C-02). Forward-only; never edit a
-- migration once merged: add a new numbered file instead.

-- Spans: known-but-unmapped schema attributes, unknown attributes (M03-T02-B2), cost,
-- end time, repo, sensing backpressure marker (M03-T06), unknown endpoint flag (M03-T03-B2).
ALTER TABLE spans ADD COLUMN IF NOT EXISTS attributes JSON;
ALTER TABLE spans ADD COLUMN IF NOT EXISTS extra JSON;
ALTER TABLE spans ADD COLUMN IF NOT EXISTS cost_usd DOUBLE;
ALTER TABLE spans ADD COLUMN IF NOT EXISTS ended_at TIMESTAMPTZ;
ALTER TABLE spans ADD COLUMN IF NOT EXISTS repo_id VARCHAR;
ALTER TABLE spans ADD COLUMN IF NOT EXISTS sensing_pending BOOLEAN DEFAULT FALSE;
ALTER TABLE spans ADD COLUMN IF NOT EXISTS unknown_endpoint BOOLEAN DEFAULT FALSE;
ALTER TABLE spans ADD COLUMN IF NOT EXISTS ingested_at TIMESTAMPTZ;

-- Sessions: cost reported by the agent itself (Claude Code), preferred over price-table cost.
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS reported_cost_usd DOUBLE;

-- Unfitted pipes (M03-T03, M03-T04): one row per distinct frame / bypass key, with counts.
--   kind = frame  : SDK span with telltale.endpoint.id = unfitted (key: repo + file + function)
--   kind = span   : unfitted SDK span with no frame (key: repo + event type + model/name)
--   kind = bypass : proxy (L0) calls with no matching SDK span (key: repo + model)
CREATE TABLE IF NOT EXISTS unfitted_events (
    event_id         VARCHAR PRIMARY KEY,
    event_key        VARCHAR NOT NULL UNIQUE,
    kind             VARCHAR NOT NULL CHECK (kind IN ('frame', 'span', 'bypass')),
    repo_id          VARCHAR,
    session_id       VARCHAR,
    model            VARCHAR,
    frame_file       VARCHAR,
    frame_function   VARCHAR,
    frame_line       INTEGER,
    occurrences      BIGINT NOT NULL DEFAULT 0,
    first_span_id    VARCHAR,
    last_span_id     VARCHAR,
    first_seen       TIMESTAMPTZ NOT NULL,
    last_seen        TIMESTAMPTZ NOT NULL,
    status           VARCHAR NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved'))
);

-- Proxy <-> SDK span matching (M03-T04). One row per proxy span; sdk_span_id NULL = unmatched.
CREATE TABLE IF NOT EXISTS proxy_matches (
    proxy_span_id    VARCHAR PRIMARY KEY,
    sdk_span_id      VARCHAR,
    method           VARCHAR CHECK (method IN ('trace', 'window')),
    ambiguous        BOOLEAN DEFAULT FALSE,
    repo_id          VARCHAR,
    session_id       VARCHAR,
    model            VARCHAR,
    started_at       TIMESTAMPTZ NOT NULL,
    updated_at       TIMESTAMPTZ NOT NULL
);

-- Coverage per repo per time window: matched / all proxy spans (M03-T04).
CREATE TABLE IF NOT EXISTS coverage_windows (
    repo_id          VARCHAR NOT NULL,
    window_start     TIMESTAMPTZ NOT NULL,
    window_s         INTEGER NOT NULL,
    proxy_spans      BIGINT NOT NULL,
    matched          BIGINT NOT NULL,
    coverage         DOUBLE NOT NULL,
    updated_at       TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (repo_id, window_start, window_s)
);

-- Inputs ingest accepted but could not map (unknown hook events, Stop transcripts), redacted.
CREATE TABLE IF NOT EXISTS ingest_extra (
    extra_id         VARCHAR PRIMARY KEY,
    source           VARCHAR NOT NULL,
    kind             VARCHAR NOT NULL,
    session_id       VARCHAR,
    payload          JSON,
    received_at      TIMESTAMPTZ NOT NULL
);
