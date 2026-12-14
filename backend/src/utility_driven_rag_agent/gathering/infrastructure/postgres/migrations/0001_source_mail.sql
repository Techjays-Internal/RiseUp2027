-- Source mail and its vectors (ADR-1217-2005, roadmap step 1).
--
-- source_mail is the record of what was received. It never changes:
-- a trigger refuses UPDATE, DELETE and TRUNCATE. The message id is the
-- id the mail already has in data/mailbox/messages.jsonl, so importing
-- twice gives the same keys.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE source_mail (
    message_id   text PRIMARY KEY,
    mailbox      text NOT NULL,
    access_scope text NOT NULL,
    thread_id    text NOT NULL,
    -- When the mail was sent. For this corpus it stands in for when the
    -- mailbox owner could first have seen it.
    sent_at      timestamptz NOT NULL,
    sender       text NOT NULL,
    recipients   text[] NOT NULL,
    cc           text[] NOT NULL,
    subject      text NOT NULL,
    body         text NOT NULL,
    quoted       text NOT NULL,
    -- sha256 over the fields above, as gathering/domain/memory.py makes it.
    source_hash  text NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now(),
    -- Full-text search: subject counts most, quoted text least.
    search       tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', subject), 'A')
        || setweight(to_tsvector('english', body), 'B')
        || setweight(to_tsvector('english', quoted), 'C')
    ) STORED
);

CREATE INDEX source_mail_search ON source_mail USING gin (search);
CREATE INDEX source_mail_eligible
    ON source_mail (mailbox, access_scope, sent_at);
CREATE INDEX source_mail_thread ON source_mail (thread_id, sent_at);

CREATE FUNCTION source_mail_is_immutable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'source_mail is immutable: % is not allowed', TG_OP;
END
$$;

CREATE TRIGGER source_mail_no_change
    BEFORE UPDATE OR DELETE ON source_mail
    FOR EACH ROW EXECUTE FUNCTION source_mail_is_immutable();

CREATE TRIGGER source_mail_no_truncate
    BEFORE TRUNCATE ON source_mail
    FOR EACH STATEMENT EXECUTE FUNCTION source_mail_is_immutable();

-- One vector per mail and embedding model. 768 dimensions is the size
-- of the pinned model, EmbeddingGemma. Search is exact, so no index on
-- the vector: at 5,532 rows a scan is fast and always gives the same
-- order.
CREATE TABLE mail_vector (
    message_id text NOT NULL REFERENCES source_mail (message_id),
    model      text NOT NULL,
    -- sha256 of the text that was embedded. A vector whose text no
    -- longer matches is stale and is rebuilt.
    text_hash  text NOT NULL,
    embedding  vector(768) NOT NULL,
    PRIMARY KEY (message_id, model)
);
