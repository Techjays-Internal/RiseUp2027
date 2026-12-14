# ADR-1217-2005: PostgreSQL and pgvector for shared retrieval
**Date:** 2026-12-17  **Status:** Decided

## Context

The mailbox and embedding cache are separate files. The new pipeline
needs the same historical view across structured, text and vector search.
The existing 768-dimensional EmbeddingGemma index matches all 5,532 emails.

## Decision

Use PostgreSQL with [pgvector](https://github.com/pgvector/pgvector) for
source records, versioned memory, full-text search and exact cosine search.
Import the validated cache by message ID. Reject stale or mismatched
vectors and rebuild them with the pinned embedding model. Keep the source
JSONL for reproducibility and the historical agents.

Filter both search paths for eligibility before ranking. Merge results by
reciprocal rank fusion with stable source ID tie-breaking. Exact search
keeps the pilot easy to reproduce at this mailbox size.

## Consequences

Add migrations, a persistent Compose database and a configurable database
URL. At planning time Docker Desktop was unavailable in WSL and no local
server responded. Support [pgserver](https://pypi.org/project/pgserver/)
under Python 3.12 as a local launcher for the same schema. The application
stays on Python 3.14. Verify both setups against the same replay fixtures.
Keep database writes in ingestion and expose read-only retrieval tools.
