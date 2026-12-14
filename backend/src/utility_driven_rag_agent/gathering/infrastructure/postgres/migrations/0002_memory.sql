-- Compiled memory (ADR-1217-1915, roadmap step 2).
--
-- A snapshot is one whole compiled memory: the mail that was read, the
-- claims found in it and the aliases learned. It is written once, in
-- one transaction, and never changed: a trigger refuses UPDATE, DELETE
-- and TRUNCATE on every table here. Compiling more mail gives a new
-- snapshot, so a run can name the exact memory it used.
--
-- A claim is one version of one fact. A correction is a later claim
-- with a link to the claim it replaces. Both stay stored. Which one
-- holds at a given time is decided when reading, from the claims
-- observed before that time (gathering/domain/memory.py).

CREATE TABLE memory_snapshot (
    -- "ms-" and the first 16 characters of the digest.
    snapshot_id      text PRIMARY KEY,
    -- sha256 over the mail, claims and aliases, in a fixed order.
    digest           text NOT NULL UNIQUE,
    label            text NOT NULL,
    mailbox          text NOT NULL,
    compiler_version text NOT NULL,
    mail_count       integer NOT NULL,
    claim_count      integer NOT NULL,
    alias_count      integer NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now()
);

-- The mail a snapshot was compiled from, with the fingerprint of the
-- text that was read.
CREATE TABLE memory_mail (
    snapshot_id text NOT NULL REFERENCES memory_snapshot (snapshot_id),
    message_id  text NOT NULL REFERENCES source_mail (message_id),
    source_hash text NOT NULL,
    PRIMARY KEY (snapshot_id, message_id)
);

CREATE TABLE claim (
    snapshot_id      text NOT NULL REFERENCES memory_snapshot (snapshot_id),
    claim_id         text NOT NULL,
    mailbox          text NOT NULL,
    access_scope     text NOT NULL,
    kind             text NOT NULL
        CHECK (kind IN ('commitment', 'request', 'decision', 'state')),
    label            text NOT NULL
        CHECK (label IN ('observed', 'stated', 'inferred')),
    claim_text       text NOT NULL,
    -- When the mailbox learned the fact: the sent time of its source.
    observed_at      timestamptz NOT NULL,
    -- When the fact applies, as the compiler wrote it (a date or a time).
    valid_from       text,
    valid_to         text,
    compiler_version text NOT NULL,
    -- The whole claim as JSON, keys included, exactly as compiled.
    body             text NOT NULL,
    PRIMARY KEY (snapshot_id, claim_id)
);

CREATE INDEX claim_eligible
    ON claim (snapshot_id, mailbox, access_scope, observed_at);

-- Where in which mail a claim comes from. The mail must be part of the
-- same snapshot.
CREATE TABLE claim_source (
    snapshot_id text NOT NULL,
    claim_id    text NOT NULL,
    position    integer NOT NULL,
    message_id  text NOT NULL,
    field       text NOT NULL CHECK (field IN ('subject', 'body', 'quoted')),
    start_at    integer NOT NULL CHECK (start_at >= 0),
    end_at      integer NOT NULL,
    quote       text NOT NULL,
    PRIMARY KEY (snapshot_id, claim_id, position),
    CHECK (end_at > start_at),
    FOREIGN KEY (snapshot_id, claim_id)
        REFERENCES claim (snapshot_id, claim_id),
    FOREIGN KEY (snapshot_id, message_id)
        REFERENCES memory_mail (snapshot_id, message_id)
);

CREATE INDEX claim_source_mail ON claim_source (message_id);

-- A link sits on the later claim: `claim_id` replaces or withdraws
-- `target_id`. Before the later claim was observed, the link does not
-- exist for a reader.
CREATE TABLE claim_link (
    snapshot_id text NOT NULL,
    claim_id    text NOT NULL,
    relation    text NOT NULL CHECK (relation IN ('supersedes', 'cancels')),
    target_id   text NOT NULL,
    position    integer NOT NULL,
    PRIMARY KEY (snapshot_id, claim_id, relation, target_id),
    CHECK (claim_id <> target_id),
    FOREIGN KEY (snapshot_id, claim_id)
        REFERENCES claim (snapshot_id, claim_id),
    FOREIGN KEY (snapshot_id, target_id)
        REFERENCES claim (snapshot_id, claim_id)
);

-- Two names for one thing, learned from one mail.
CREATE TABLE claim_alias (
    snapshot_id text NOT NULL REFERENCES memory_snapshot (snapshot_id),
    position    integer NOT NULL,
    route       text NOT NULL,
    alias       text NOT NULL,
    canonical   text NOT NULL,
    observed_at timestamptz NOT NULL,
    message_id  text NOT NULL,
    PRIMARY KEY (snapshot_id, position),
    FOREIGN KEY (snapshot_id, message_id)
        REFERENCES memory_mail (snapshot_id, message_id)
);

CREATE FUNCTION memory_is_write_once() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is write-once: % is not allowed', TG_TABLE_NAME, TG_OP;
END
$$;

CREATE TRIGGER memory_snapshot_no_change
    BEFORE UPDATE OR DELETE ON memory_snapshot
    FOR EACH ROW EXECUTE FUNCTION memory_is_write_once();
CREATE TRIGGER memory_snapshot_no_truncate
    BEFORE TRUNCATE ON memory_snapshot
    FOR EACH STATEMENT EXECUTE FUNCTION memory_is_write_once();

CREATE TRIGGER memory_mail_no_change
    BEFORE UPDATE OR DELETE ON memory_mail
    FOR EACH ROW EXECUTE FUNCTION memory_is_write_once();
CREATE TRIGGER memory_mail_no_truncate
    BEFORE TRUNCATE ON memory_mail
    FOR EACH STATEMENT EXECUTE FUNCTION memory_is_write_once();

CREATE TRIGGER claim_no_change
    BEFORE UPDATE OR DELETE ON claim
    FOR EACH ROW EXECUTE FUNCTION memory_is_write_once();
CREATE TRIGGER claim_no_truncate
    BEFORE TRUNCATE ON claim
    FOR EACH STATEMENT EXECUTE FUNCTION memory_is_write_once();

CREATE TRIGGER claim_source_no_change
    BEFORE UPDATE OR DELETE ON claim_source
    FOR EACH ROW EXECUTE FUNCTION memory_is_write_once();
CREATE TRIGGER claim_source_no_truncate
    BEFORE TRUNCATE ON claim_source
    FOR EACH STATEMENT EXECUTE FUNCTION memory_is_write_once();

CREATE TRIGGER claim_link_no_change
    BEFORE UPDATE OR DELETE ON claim_link
    FOR EACH ROW EXECUTE FUNCTION memory_is_write_once();
CREATE TRIGGER claim_link_no_truncate
    BEFORE TRUNCATE ON claim_link
    FOR EACH STATEMENT EXECUTE FUNCTION memory_is_write_once();

CREATE TRIGGER claim_alias_no_change
    BEFORE UPDATE OR DELETE ON claim_alias
    FOR EACH ROW EXECUTE FUNCTION memory_is_write_once();
CREATE TRIGGER claim_alias_no_truncate
    BEFORE TRUNCATE ON claim_alias
    FOR EACH STATEMENT EXECUTE FUNCTION memory_is_write_once();
