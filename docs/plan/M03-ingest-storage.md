# M03 — Ingest and storage

- **Purpose:** Receive spans (OTLP from SDK, proxy and collector; hook payloads from Claude Code), normalise them to the core schema, resolve endpoints, split payloads, match proxy spans to SDK spans, write DuckDB, and queue spans for sensing.
- **Depends on:** M00
- **Provides:** `server/ingest/` library + routes `POST /ingest/otlp`, `POST /ingest/hook`; `server/storage/` repository layer; queue interface.
- **Owns folders:** `server/ingest/`, `server/storage/`
- **Design refs:** LLD "Span schema", "Data model"; Technical doc "Data handling".

---

## Tasks

### - [x] M03-T01 — Storage layer
**Subtasks**
- [x] `DuckDBStorage` implementing `core.config` `StorageBackend`; backend chosen from `storage.backend` config (DuckDB default; Postgres/ClickHouse stubs raise "not implemented in this build"); applies `core/sql/schema.sql`, single writer, thread-safe read connections
- [x] No module outside `server/storage/` imports DuckDB directly (enforced by a lint/import test)
- [x] Repository methods: `upsert_session`, `insert_span`, `upsert_payload`, `insert_reading`, `upsert_finding`, `upsert_endpoint`, `record_rename`, `insert_scan`, query helpers used by M09
- [x] Schema version table and forward-only migrations folder
- [x] Retention job: delete payloads past `expires_at` (default 7 days)

**Test cases**
- [x] M03-T01-G1 Insert and read back every record type with all fields intact
- [x] M03-T01-G2 Concurrent readers during writes return consistent results
- [x] M03-T01-G3 Retention job deletes expired payloads only; spans remain
- [x] M03-T01-G4 Changing `storage.url` in config writes to the new file with no code change
- [x] M03-T01-B1 Second process trying to open as writer → clear error, no corruption
- [x] M03-T01-B3 `storage.backend: postgres` → startup fails with "not implemented in this build"
- [x] M03-T01-B2 Migration from an older schema version applies; a newer DB version refuses to open with a clear message

---

### - [x] M03-T02 — OTLP ingest and normalisation
**Subtasks**
- [x] `POST /ingest/otlp` (FastAPI router, mounted by M09) accepting OTLP/HTTP JSON and protobuf
- [x] Normaliser: map OpenInference and OpenLLMetry attribute variants to `core.schema` (shared table with M01); derive `telltale.event.type`
- [x] Payload split: move redacted input/output to `payloads` keyed by content hash; spans keep `payload_hash`
- [x] Session rollups: calls, tokens, cost per session (cost from a model price table in `server/storage/prices.yaml`)

**Test cases**
- [x] M03-T02-G1 Each `fixtures/otlp/*.json` ingests and produces the expected row counts
- [x] M03-T02-G2 OpenInference and OpenLLMetry versions of the same call normalise to identical span rows
- [x] M03-T02-G3 Session totals equal the sum of span tokens
- [x] M03-T02-B1 Malformed OTLP → 400 with a reason; nothing written
- [x] M03-T02-B2 Span with unknown attributes → stored, unknowns kept in an `extra` JSON column
- [x] M03-T02-B3 Duplicate span ID delivered twice → stored once (idempotent)
- [x] M03-T02-B4 Unknown model in price table → cost null, warning once per model

---

### - [x] M03-T03 — Endpoint resolution and unfitted pipes
**Subtasks**
- [x] Load endpoints from storage (synced from manifests by M08) and attach endpoint records to spans
- [x] `unfitted` spans create an `unfitted_event` (frame, model, session) and emit an internal event for M08's targeted scan
- [x] Mark endpoints `active` on first span; track call counts per endpoint

**Test cases**
- [x] M03-T03-G1 `unfitted.json` fixture → one unfitted event with the recorded frame
- [x] M03-T03-G2 Known endpoint spans increment that endpoint's call count
- [x] M03-T03-B1 Same unfitted frame seen 50 times → one event, occurrence count 50
- [x] M03-T03-B2 Span referencing an endpoint ID not in storage → stored, flagged `unknown_endpoint`

---

### - [x] M03-T04 — Proxy ↔ SDK span matching and coverage
**Subtasks**
- [x] Match L0 proxy spans to SDK spans by trace ID, else by (session, model, time window ±2 s)
- [x] Unmatched proxy spans → unfitted events (calls that bypass the SDK)
- [x] Coverage metric per repo: matched ÷ all proxy spans, stored per time window

**Test cases**
- [x] M03-T04-G1 Proxy and SDK spans with the same trace ID are linked
- [x] M03-T04-G2 No shared trace ID but same session and model within window → linked
- [x] M03-T04-G3 Coverage = 0.75 for a fixture with 3 of 4 proxy calls matched
- [x] M03-T04-B1 Two candidate SDK spans in the window → nearest in time chosen, ambiguity logged
- [x] M03-T04-B2 Proxy span arrives before the SDK span → matched when the SDK span arrives

---

### - [x] M03-T05 — Hook ingest (Claude Code payloads)
**Subtasks**
- [x] `POST /ingest/hook` accepting the event types from LLD "Claude Code bridge" (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop`)
- [x] Map each to sessions and spans with event types (`user_input`, `shell`, `file_write`, `network`, `tool_call`, `tool_result`); endpoint per tool name (`claude-code › Bash`)
- [x] Redact payloads on arrival (defence in depth; the hook redacts too)

**Test cases**
- [x] M03-T05-G1 `claude_code_hooks.json` fixture → one session, spans with correct event types
- [x] M03-T05-G2 `PreToolUse` Bash → `shell` span with the command in redacted input
- [x] M03-T05-B1 Unknown hook event name → 202 accepted, stored as `extra`, warning logged
- [x] M03-T05-B2 Payload missing `session_id` → 400, nothing written

---

### - [x] M03-T06 — Sensor queue interface
**Subtasks**
- [x] `SpanQueue` protocol (`put(span_id)`, `get()`, `ack()`), asyncio implementation; spans enqueued after commit
- [x] Backpressure: bounded queue; when full, spans are stored but marked `sensing_pending`; a sweeper re-enqueues them

**Test cases**
- [x] M03-T06-G1 Every stored span is enqueued exactly once
- [x] M03-T06-B1 Queue full → spans still stored and later sensed by the sweeper
- [x] M03-T06-B2 Consumer crash mid-span → span re-delivered (not acked)

---

## Module demo — `make demo-M03`
Ingests every OTLP fixture into a fresh DuckDB file and prints a summary.
```
$ make demo-M03
ingested 9 fixtures → data/demo-M03.duckdb
sessions 7 | spans 142 | payloads 118 | endpoints 23 (2 unfitted)
proxy↔sdk matched 31/33 → coverage 0.94
top session t-demo: 41 calls, in=18,402 out=2,210 tokens, $0.09
```

## Acceptance
- [x] All fixtures ingest with expected counts
- [x] Ingest is idempotent and never writes raw secrets
- [x] Coverage metric available per repo
