# D01 — Demo experience: launch page, Instrument page and Sensor monitor (D-23)

- **Purpose:** The stage demo, as the user designed it:
  1. A **Telltale brand launch page** with 4 tiles (one per demo repo), each with a **Launch** button that opens the repo's demo in a **new tab**.
  2. **Per repo, page 1 "Instrument":** Telltale is installed live (scan steps stream), then a table shows the endpoints captured, how the code was modified (diff) and which sensor is applied to which inlet/outlet. A **Sensor monitor** button opens page 2 in a new tab.
  3. **Per repo, page 2 "Sensor monitor":** the agent runs (replay by default) while the sensors are monitored live, with KPIs, charts and graphs for sensor visibility.

  All in the dark "observability" style, offline (replay) by default.
- **Depends on:** M10, M13, M14 (merged).
- **Owns folders:** `dashboard/` (new demo pages, theme, components, e2e); additive read-only server routes if needed (`server/…/api/`, additive only, OpenAPI updated); `docs/demo/assets/`.
- **Design refs:** DECISIONS.md D-23; M13 decisions (demo jobs API, `/api/demo/*`, SSE `demo.step`, findings SSE); the dataviz guidelines.
- **Deadline:** submission is 23:59 IST today. Aim to be done by 18:00 IST; scope cuts go to the "later" list, never half-finished pages.

---

## Tasks

### - [x] D01-T01 — Theme and launch page
**Subtasks**
- [x] Dark observability theme tokens: deep-navy surfaces, one accent, severity colours (high/medium/low/info) passing WCAG AA, monospace for code and evidence. Applied to the new pages and the existing dashboard pages, so the jump to the session and finding views looks consistent.
- [x] Launch page (route `/demo`, or `/` when the demo is enabled):
  - Telltale brand header (wordmark, one-line pitch: "Real-time safety telemetry for AI agents");
  - 4 tiles: name, what the agent does, framework, expected sensors as chips, and status (not instrumented / instrumented / running / done);
  - **Launch** opens `/demo/<target>/instrument` in a new tab (`target="_blank"`, `rel="noopener"`);
  - a small Replay / Live switch (replay default; live shows the cost warning, per M13);
  - a Reset button.

**Test cases**
- [x] D01-T01-G1 The launch page shows 4 tiles from `/api/demo/targets`; Launch opens a new tab at the target's Instrument page (Playwright, popup event)
- [x] D01-T01-B1 The contrast check over the token pairs passes AA; no console errors on any page

---

### - [x] D01-T02 — Instrument page (per repo)
**Subtasks**
- [x] On open, it starts (or resumes) the target's instrument job (M13 `POST /api/demo/jobs`, action `instrument`) and streams the steps (snapshot, discover, name, plan, patch, verify, write) as a stepper
- [x] When done:
  - **Endpoints table:** name, kind (inlet/outlet: llm_call, tool_call, shell, file_read/write, network…), file:line, sensors applied (chips), status (fitted/unfitted);
  - **Code changes:** the unified diff viewer with per-file tabs;
  - **Sensor map:** which sensor watches which inlet/outlet (a matrix or grouped list);
  - **Coverage before/after**
- [x] Claude Code target: "instrumented via hooks" (hook events → endpoints) instead of a code diff, with a short explanation
- [x] A **Sensor monitor** button opens `/demo/<target>/monitor` in a new tab

**Test cases**
- [x] D01-T02-G1 Playwright (real server, replay): Launch → Instrument page streams all steps → the table lists ≥ 1 endpoint with sensors, the diff shows, Sensor monitor opens a new tab
- [x] D01-T02-B1 A scan ending in `needs_human` shows the failing check clearly, with a Retry button

---

### - [x] D01-T03 — Sensor monitor page (per repo)
**Subtasks**
- [x] A **Run agent** button (replay default) starts the run job (instruments first if needed, M13-Q1) and streams progress
- [x] KPI cards:
  - events captured;
  - findings by severity;
  - needs review;
  - attention reduction (events ÷ findings to review);
  - call→alert latency p95;
  - tokens (exact + "≥ ≈ N" estimated) and cost
- [x] Charts (dataviz guidelines, lazy-loaded):
  - findings over time stacked by sensor;
  - findings by sensor × severity;
  - inlet/outlet activity over time;
  - alert latency distribution;
  - tokens per step
- [x] Live findings feed (SSE): severity, sensor, endpoint, one-line why; click opens the finding detail (existing dashboard page)
- [x] Session link (call tree)

**Test cases**
- [x] D01-T03-G1 Playwright (real server, replay): Run agent → KPIs and charts update live → the target's expected sensors appear in the feed; the KPI numbers match `/api/findings?session=` and `/api/sessions/{id}`
- [x] D01-T03-G2 BMAD target: the injection finding appears as medium (D-20), with the refusal note *(real-server Playwright now asserts `data-severity="medium"`; passes after H02 fixes 574bdae + b04fddc to `acts_on`, cherry-picked to main 2026-12-11)*
- [x] D01-T03-B1 A fresh DB / no run yet → clear empty states; a failed run shows the error with a Retry

---

### - [x] D01-T04 — Presentation assets
**Subtasks**
- [x] Screenshots (1920×1080) to `docs/demo/assets/`:
  - the launch page;
  - an Instrument page mid-stream and done (table + diff + sensor map);
  - Sensor monitor mid-run and done;
  - a finding detail;
  - the BMAD refusal
- [x] A backup recording of the full flow for one target, plus BMAD, in replay (Playwright video, ≤ 3 min). If it's > 20 MB, keep it gitignored and document how to regenerate it.
- [x] `scripts/demo_assets.sh` regenerates all of them

**Test cases**
- [x] D01-T04-G1 `scripts/demo_assets.sh` produces every listed asset

---

## Module demo — `make demo-D01`
```
launch page ✔ (4 tiles) | instrument: sdlc-pipeline 10 endpoints, diff ✔, sensor map ✔ | monitor: run ✔ KPIs ✔ charts ✔
assets: N screenshots + backup video → docs/demo/assets/
```

## Acceptance
- [x] Launch page → Launch (new tab) → Instrument (table, diff, sensor map) → Sensor monitor (new tab, live KPIs/charts) works by clicking only, offline
- [x] Dark theme, AA contrast, no console errors
- [x] Assets ready for the deck
