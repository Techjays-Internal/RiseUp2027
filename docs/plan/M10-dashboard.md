# M10 — Dashboard UI

- **Purpose:** The React dashboard: overview, ranked findings that explain themselves, sessions as call trees, named endpoints with rename, scans with diffs, tokens and cost. Shows only what needs attention first; detail on demand.
- **Depends on:** M09. *Soft:* T01–T03 can start after M00 using mocks generated from `core/api/openapi.yaml`.
- **Provides:** `dashboard/` (React + Vite + TypeScript + Tailwind), built into `server/static`; shell and routing used by M13's Demo page.
- **Owns folders:** `dashboard/`
- **Design refs:** LLD "Server API and dashboard" (pages table). No session summaries anywhere in the UI.

---

## Tasks

### - [x] M10-T01 — Scaffold, API client, mocks *(soft-start after M00)*
**Subtasks**
- [x] Vite + React + TS + Tailwind; routing; layout shell with nav (Overview, Findings, Sessions, Endpoints, Scans, Tokens, Demo)
- [x] Typed API client generated from `core/api/openapi.yaml`
- [x] MSW mocks from OpenAPI examples for development and tests
- [x] SSE hook `useStream()` with reconnect
- [x] Vitest + Testing Library + Playwright set up; `make test M=M10` runs them

**Test cases**
- [x] M10-T01-G1 App renders the shell with all nav items
- [x] M10-T01-G2 Generated client types compile against the spec
- [x] M10-T01-B1 API unreachable → global banner "Telltale server not reachable", no blank screen
- [x] M10-T01-B2 SSE disconnect → reconnects with backoff, shows status dot

---

### - [x] M10-T02 — Overview page *(soft-start)*
**Subtasks**
- [x] KPI tiles: coverage, events captured, needing review, tokens, cost
- [x] Attention-reduction line ("1,240 events → 3 need review")
- [x] Findings by sensor (bar chart), newest high-severity findings list

**Test cases**
- [x] M10-T02-G1 Tiles show values from the mocked `/api/overview`
- [x] M10-T02-B1 Zero data → friendly empty state, not zeros with broken charts

---

### - [x] M10-T03 — Findings list and detail *(soft-start)*
**Subtasks**
- [x] Ranked list with severity, sensor, endpoint name, session, step, state, occurrences; filters and search
- [x] Detail: what happened, why risky, where, what to do; evidence span highlighted in redacted payload; linked spans (e.g. admission → earlier step); model version and fallback flag
- [x] Verdict buttons (confirmed / false positive + note) calling M09
- [x] Live insert of `finding.new` events with a subtle highlight

**Test cases**
- [x] M10-T03-G1 List order matches API ranking
- [x] M10-T03-G2 Evidence highlight covers the exact offsets from the API
- [x] M10-T03-G3 Verdict click updates state optimistically and persists
- [x] M10-T03-B1 Verdict API returns 409 → UI shows "already decided" and reverts
- [x] M10-T03-B2 Finding with fallback flag shows a "rule fallback" badge

---

### - [x] M10-T04 — Sessions page
**Subtasks**
- [x] Session list with agent, start, calls, tokens, cost, findings count
- [x] Session detail: calls in order as a tree (workflow → agent → llm/tool/shell), endpoint names, durations, token counts; payloads load on click; findings pinned to their spans
- [x] Replay-mode badge for replayed sessions

**Test cases**
- [x] M10-T04-G1 Tree nesting matches `/api/sessions/{id}/spans`
- [x] M10-T04-G2 Clicking a span loads its redacted payload
- [x] M10-T04-B1 Session with 2,000 spans renders with virtualisation under 1 s

---

### - [x] M10-T05 — Endpoints page
**Subtasks**
- [x] Table: name, description, kind, position, layer, sensors, calls, status (active, removed, provisional, unfitted), name source and lock
- [x] Inline rename (locks the name) via `PATCH /api/endpoints/{id}`
- [x] Unfitted endpoints highlighted with "Scan now (targeted)" action

**Test cases**
- [x] M10-T05-G1 Rename shows lock icon and persists after refresh
- [x] M10-T05-B1 Invalid name (empty) → inline validation error, no request sent

---

### - [x] M10-T06 — Scans and Tokens pages
**Subtasks**
- [x] Scans: timeline by commit (full/diff/targeted), coverage before→after, per-node agent reports, patch diff viewer, regression alerts; "Scan now" (full/diff)
- [x] Tokens: input/output/cache tokens and cost by session, endpoint, model; date range

**Test cases**
- [x] M10-T06-G1 Diff viewer renders the patch from `/api/scans/{id}`
- [x] M10-T06-G2 Live `scan.progress` events advance the node stepper
- [x] M10-T06-B1 Scan in `needs_human` state shows the reason and the failing check

---

### - [x] M10-T07 — Integration against the real server
**Subtasks**
- [x] Switch from mocks to M09 server; build into `server/static`
- [x] Playwright e2e: ingest fixtures → findings appear → verdict → rename

**Test cases**
- [x] M10-T07-G1 E2E flow passes against a running server with fixtures
- [x] M10-T07-B1 Production build has no console errors on any page

---

## Module demo — `make demo-M10`
```
$ make demo-M10
server + dashboard ... http://localhost:8080
loaded fixtures ...... 7 sessions, 6 findings
playwright e2e ....... 9 passed (overview, findings, verdict, rename, sessions, scans, tokens)
screenshots .......... docs/progress/screens/M10-*.png
```

## Acceptance
- [x] Every page works against the real API with fixture data
- [x] Findings explain what, why, where, what to do
- [x] No summaries; drill-down from finding → span → payload works
