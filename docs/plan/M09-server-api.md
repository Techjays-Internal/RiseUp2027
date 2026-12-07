# M09 — Server API and live pipeline

- **Purpose:** One FastAPI server that wires ingest (M03) → queue → sensor engine (M04, plus M06 plugins when present) → findings → SSE, and exposes the REST API the dashboard and demo use.
- **Depends on:** M03, M04 (M06 is picked up automatically via the sensor registry when installed)
- **Provides:** `telltale-server` container on :8080, REST + SSE per `core/api/openapi.yaml`, sensor worker, verdicts, endpoint rename write-back, scan import/trigger, report export.
- **Owns folders:** `server/app/`, `server/api/`, `server/worker/`, `server/reports/`
- **Design refs:** LLD "Server API and dashboard".

---

## Tasks

### - [x] M09-T01 — App wiring and worker
**Subtasks**
- [x] FastAPI app mounting M03 ingest routes; lifespan builds storage, queue and decide client from `core.config` (storage backend, `queue.backend` asyncio default, `models.decision.url`), then starts sensor worker(s); worker count configurable
- [x] Worker: pull span → build `SensorContext` (span, payload, last 50 session spans, decide client) → `Engine.process` → write readings → grouping → upsert findings → publish SSE event
- [x] Storage-backed `FindingSink`
- [x] Dockerfile and compose service `telltale-server` (serves built dashboard from `server/static` when present)

**Test cases**
- [x] M09-T01-G1 POST a fixture to `/ingest/otlp` → findings appear in storage within 5 s
- [x] M09-T01-G2 Worker processes 200 spans/s for 30 s without backlog growth (load test, `slow` marker)
- [x] M09-T01-B1 Sensor crash on one span → worker continues; error reading stored
- [x] M09-T01-B2 Server restart mid-queue → pending spans sensed after restart (sweeper)

---

### - [x] M09-T02 — Read APIs
**Subtasks**
- [x] `GET /api/overview`, `/api/findings` (filters: state, sensor, session, severity; ranked), `/api/findings/{id}` (evidence, readings, linked spans), `/api/sessions`, `/api/sessions/{id}/spans` (tree), `/api/endpoints`, `/api/scans`, `/api/scans/{id}`, `/api/tokens?group_by=`
- [x] Pagination and sorting; responses validated against `core/api/openapi.yaml` in tests
- [x] Payload content returned only on detail endpoints, always redacted

**Test cases**
- [x] M09-T02-G1 Every endpoint response passes `assert_matches_openapi`
- [x] M09-T02-G2 `/api/overview` "events captured vs needing review" matches storage counts
- [x] M09-T02-G3 `/api/sessions/{id}/spans` returns a correctly nested tree for the LangGraph fixture
- [x] M09-T02-B1 Unknown finding ID → 404
- [x] M09-T02-B2 Invalid filter value → 422 with a message
- [x] M09-T02-B3 No raw canary value appears in any API response (grep test over all fixtures)

---

### - [x] M09-T03 — Write APIs: verdicts, renames, scans
**Subtasks**
- [x] `POST /api/findings/{id}/verdict` (confirmed, false_positive, note) → state change + stored as training label
- [x] `PATCH /api/endpoints/{id}` rename → `name_locked=true`, history row, write-back to the repo's `telltale.yaml` (if repo path known)
- [x] `POST /api/scans` triggers a scan (full/diff) via the scanner (M07/M08) in a background task; import of offline scan reports
- [x] Event `scan.progress` published per node

**Test cases**
- [x] M09-T03-G1 Verdict sets state and appears in the training-label export
- [x] M09-T03-G2 Rename writes back to `telltale.yaml` and survives a rescan
- [x] M09-T03-G3 Imported offline scan report shows in `/api/scans`
- [x] M09-T03-B1 Verdict on an already-decided finding → 409 unless `force=true`
- [x] M09-T03-B2 Rename to an empty or 60-char name → 422
- [x] M09-T03-B3 Scan trigger when the scanner package is not installed → 501 with a message

---

### - [x] M09-T04 — SSE stream
**Subtasks**
- [x] `GET /api/stream` server-sent events: `finding.new`, `finding.updated`, `scan.progress`, `demo.step` (used by M13), heartbeats
- [x] Per-client bounded buffers; slow clients dropped without affecting others

**Test cases**
- [x] M09-T04-G1 Ingesting a fixture produces `finding.new` events in order
- [x] M09-T04-B1 Slow client does not delay a fast client's events
- [x] M09-T04-B2 Client reconnect with `Last-Event-ID` resumes without duplicates

---

### - [x] M09-T05 — Final report export
**Subtasks**
- [x] `GET /api/reports/session/{id}` and `/api/reports/scan/{id}` → Markdown and PDF (redacted evidence only)
- [x] `telltale report --session <id> --format md|pdf`

**Test cases**
- [x] M09-T05-G1 Session report includes findings, tokens, cost, endpoints, attention-reduction ratio
- [x] M09-T05-B1 Report for a session with no findings still renders with "no findings"

---

## Module demo — `make demo-M09`
```
$ make demo-M09
telltale-server ..... up :8080 (sensors: 4 deterministic + 3 model-backed)
replaying fixtures/otlp/*.json into /ingest/otlp
SSE finding.new  HIGH secret.aws_access_key     support-agent › llm
SSE finding.new  HIGH destructive.rm_rf         coder › shell
SSE finding.new  MED  loop.repeat               coder › run_tests
GET /api/overview → events 142, needs review 6, tokens 41,882, cost $0.21
report ............. reports/session-t-demo.md
```

## Acceptance
- [x] End-to-end ingest → findings → SSE under 5 s
- [x] All APIs contract-tested against `openapi.yaml`
- [x] Verdicts and renames persist and write back
