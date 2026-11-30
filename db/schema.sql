-- Gap Finder schema for Neon (PostgreSQL).
-- Apply once to an empty database:  psql "$DATABASE_URL" -f db/schema.sql
-- Nothing here stores credentials. Deals in production use real anonymised documents only.

CREATE EXTENSION IF NOT EXISTS pgcrypto;  -- gen_random_uuid()

-- Reality base versions: one row per published version of config/reality_base.json.
-- Every run points at the version it was judged against.
CREATE TABLE IF NOT EXISTS reality_versions (
    version        text PRIMARY KEY,               -- e.g. "2026.12"
    content        jsonb NOT NULL,                 -- the full reality base document
    owner          text,                           -- who maintains it
    created_at     timestamptz NOT NULL DEFAULT now()
);

-- One row per deal (fictional or anonymised). No customer names or contacts.
CREATE TABLE IF NOT EXISTS deals (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    alias          text NOT NULL UNIQUE,           -- e.g. "harbor_health"
    created_at     timestamptz NOT NULL DEFAULT now()
);

-- Documents that belong to a deal. The body is stored so a run can be reproduced.
CREATE TABLE IF NOT EXISTS documents (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    deal_id        uuid NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    name           text NOT NULL,                  -- e.g. "sow_v2.md"
    kind           text NOT NULL CHECK (kind IN ('sales', 'delivery')),
    body           text NOT NULL,
    body_sha256    text NOT NULL,                  -- detects when a document changes between runs
    uploaded_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (deal_id, name, body_sha256)
);

-- One row per analysis run on a deal.
CREATE TABLE IF NOT EXISTS runs (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    deal_id            uuid NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    reality_version    text NOT NULL REFERENCES reality_versions(version),
    engine             text NOT NULL CHECK (engine IN ('offline', 'claude', 'manual')),
    backend            text,                       -- 'anthropic', 'openai-compatible', or null
    model              text,                       -- the model name used, if any
    started_at         timestamptz NOT NULL DEFAULT now(),
    finished_at        timestamptz,
    commitment_count   integer NOT NULL DEFAULT 0,
    high_risk_count    integer NOT NULL DEFAULT 0, -- unsupported + conflict
    needs_review_count integer NOT NULL DEFAULT 0, -- ambiguous + unverified
    readiness_pct      numeric(5,2),               -- share covered
    variance_ratio     numeric(5,2),               -- weighted share (see config/categories.json)
    notes              text
);
-- Older versions of this schema allowed more document kinds. Replace the rule so re-running is safe.
ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_kind_check;
UPDATE documents SET kind = 'sales' WHERE kind NOT IN ('sales', 'delivery');
ALTER TABLE documents ADD CONSTRAINT documents_kind_check CHECK (kind IN ('sales', 'delivery'));
CREATE INDEX IF NOT EXISTS runs_deal_started_idx ON runs (deal_id, started_at DESC);

-- The commitments a run found, with the exact quote they came from.
CREATE TABLE IF NOT EXISTS commitments (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id           uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    code             text NOT NULL,                -- "C-001", unique within a run
    text             text NOT NULL,
    source_document  text NOT NULL,
    source_quote     text,
    category         text NOT NULL,
    is_measurable    boolean NOT NULL,
    in_sow           boolean NOT NULL,
    UNIQUE (run_id, code)
);

-- The judgement for each commitment. Human review is kept separately below.
CREATE TABLE IF NOT EXISTS assessments (
    commitment_id          uuid PRIMARY KEY REFERENCES commitments(id) ON DELETE CASCADE,
    status                 text NOT NULL CHECK (status IN ('covered', 'ambiguous', 'unsupported', 'conflict', 'unverified')),
    reality_ref            text,                   -- CAP-... or CON-..., or null
    rationale              text,
    question_for_delivery  text,
    safer_wording          text
);

-- Human decisions on an assessment. Keeps the AI's original verdict untouched.
CREATE TABLE IF NOT EXISTS reviews (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    commitment_id    uuid NOT NULL REFERENCES commitments(id) ON DELETE CASCADE,
    reviewer         text NOT NULL,                -- name or email of the person reviewing
    final_status     text NOT NULL CHECK (final_status IN ('covered', 'ambiguous', 'unsupported', 'conflict', 'unverified')),
    note             text,
    reviewed_at      timestamptz NOT NULL DEFAULT now()
);

-- Labelled expectations for evaluation, from eval/labels_*.json.
CREATE TABLE IF NOT EXISTS labels (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    deal_id          uuid NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    match_text       text NOT NULL,                -- phrase that identifies the commitment
    expected_status  text NOT NULL CHECK (expected_status IN ('covered', 'ambiguous', 'unsupported', 'conflict', 'unverified')),
    labelled_by      text,
    UNIQUE (deal_id, match_text)
);
