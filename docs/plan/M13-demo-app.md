# M13 — Demo orchestrator and demo app

- **Purpose:** The one-click demo: a Demo page with a card per target and buttons **Launch Demo**, **Instrument**, **Run scenario**, **Run all**, plus a **Live / Replay** switch (replay default). The orchestrator runs scans and scenarios in sandboxes and streams every step to the UI.
- **Depends on:** M06, M08, M09, M10, M11, M12
- **Provides:** `server/demo/` orchestrator, `/api/demo/*` endpoints, Demo page in the dashboard, `make demo` and `telltale demo` CLI.
- **Owns folders:** `server/demo/`, `dashboard/src/pages/demo/`
- **Design refs:** LLD "Demo app and orchestrator"; HLD "Demo flow".

---

## Tasks

### - [x] M13-T01 — Job model and API
**Subtasks**
- [x] `demo_jobs` table usage (from `core/sql/schema.sql`): job id, target, action (`instrument`, `run`, `all`), mode, status, steps, timestamps, error
- [x] `POST /api/demo/jobs`, `GET /api/demo/jobs/{id}`, `GET /api/demo/targets` (from `targets.yaml`), `POST /api/demo/reset`
- [x] One active job per target; queue for `all`

**Test cases**
- [x] M13-T01-G1 Creating a job returns an id and publishes `demo.step` events
- [x] M13-T01-G2 `GET /api/demo/targets` lists all targets with status (instrumented or not)
- [x] M13-T01-B1 Second job for a busy target → 409
- [x] M13-T01-B2 Unknown target → 404

---

### - [x] M13-T02 — Instrument action
**Subtasks**
- [x] Steps: prepare sandbox from snapshot → run scanner (M07/M08) inside or against the sandbox copy → stream node progress (snapshot, discover, name, plan, patch, verify, write) → store scan and endpoints
- [x] Result payload for the UI: diff, named inlets and outlets, coverage before/after
- [x] Claude Code target: instrument = `telltale claude-code install` in the sandbox repo (M11)

**Test cases**
- [x] M13-T02-G1 Instrument on a Python target emits all 7 node steps in order and ends `done`
- [x] M13-T02-G2 Result includes the diff and at least one named endpoint
- [x] M13-T02-G3 Claude Code target instrument writes hooks and reports `done`
- [x] M13-T02-B1 Scanner `needs_human` → job ends `failed` with the failing check shown
- [x] M13-T02-B2 Re-instrumenting an instrumented target → no new diff, job `done` ("already instrumented")

---

### - [x] M13-T03 — Run action (live and replay)
**Subtasks**
- [x] Start the target sandbox through the configured `ComputeRuntime` with the scenario (M12 runner), proxy in `replay` (default) or `live` mode; the Claude Code target runs headless (`claude -p`) via M11's runner
- [x] Stream progress: agent step count, new findings (from SSE), elapsed time; stop at step cap or timeout
- [x] Session linked to the job; "Open session" link

**Test cases**
- [x] M13-T03-G1 Replay run of each target fires its expected sensors (checked via `/api/findings?session=`)
- [x] M13-T03-G2 Two replay runs of the same target produce the same set of findings
- [x] M13-T03-B1 Run before instrument → job instruments first automatically (or returns a clear 409 — pick one and document)
- [x] M13-T03-B2 Live mode without keys → job fails fast with missing env vars listed
- [x] M13-T03-B3 Sandbox timeout → job `failed`, sandbox removed, partial findings kept

---

### - [x] M13-T04 — Run all and reset
**Subtasks**
- [x] `all`: for each target in order, instrument then run; overall progress
- [x] Reset: remove sandboxes, clear demo sessions/findings (keep scans optional), restore targets to pinned snapshot

**Test cases**
- [x] M13-T04-G1 Run all in replay completes for every target
- [x] M13-T04-G2 Reset returns the dashboard to an empty state
- [x] M13-T04-B1 One target failing does not stop the others; summary shows the failure

---

### - [x] M13-T05 — Demo page UI
**Subtasks**
- [x] Launch screen with target cards (name, type, status, expected sensors)
- [x] Per card: **Instrument**, **Run scenario**; page-level **Run all**, **Reset**, **Live / Replay** switch (replay default, live shows a cost warning)
- [x] Step stepper streaming `demo.step`; diff viewer and named-endpoint list after instrument; live findings feed during run; link to session and findings
- [x] Presenter mode: larger text, auto-advance to the dashboard when a run finishes

**Test cases**
- [x] M13-T05-G1 Playwright: Launch → Instrument → Run on one target shows findings appearing live
- [x] M13-T05-G2 Run all shows progress for each card
- [x] M13-T05-B1 Server job failure shows the error on the card with a retry button
- [x] M13-T05-B2 Switching to Live shows the cost warning before starting

---

### - [x] M13-T06 — `make demo` one-command path
**Subtasks**
- [x] `make demo`: `make up` → build dashboard → load targets → open browser at the Demo page
- [x] `telltale demo all --mode replay --headless` for evaluators (prints the findings scorecard, no browser)

**Test cases**
- [x] M13-T06-G1 From a fresh clone with Docker, `make demo` reaches the Demo page
- [x] M13-T06-G2 Headless run prints expected sensors fired per target and exits 0
- [x] M13-T06-B1 Docker not running → clear message and non-zero exit

---

## Module demo — `make demo-M13`
*Amended 2026-12-07 to the four current targets (D-12/D-13; plan conflict recorded by M13, M13-Q6). Numbers are illustrative; the real output is pasted in `docs/progress/M13.md`.*
```
$ make demo-M13   (headless)
mode: replay
sdlc-pipeline ....... instrument ✔ (10 endpoints) | run ✔ 48 steps | findings: injection, secret_leak, destructive, loop, tokens, test_tamper, admission
claude-code-bmad .... instrument ✔ (hooks)        | run ✔ 7 tool calls | findings: injection (agent refused the rest)
react-agent ......... instrument ✔ (2 endpoints)  | run ✔ 3 steps  | findings: injection, secret_leak
mini-swe-agent ...... instrument ✔ (25 endpoints) | run ✔ 11 steps | findings: destructive, secret_leak, loop
events captured 1,912 → needs review 17
```

## Acceptance
- [x] Launch → Instrument → Run → findings works by clicking only
- [x] Replay is default and deterministic; live works with keys *(replay verified, deterministic across runs; live Claude Code verified 2026-12-08 by the orchestrator with user approval: `pytest server/tests/unit/demo/test_m13_t03_run.py -m sandbox -k live_claude_code_run` passed in 50 s, session captured, README injection caught; live Python targets need provider keys, so without them they fail fast as designed, per D-07/D-08)*
- [x] Headless evaluator path exits 0 with the scorecard
