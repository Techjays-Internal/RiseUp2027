# Build status

Claude Code updates this table when it claims, blocks or finishes a module (see `CLAUDE.md` sections 2 and 5). Start a module only when every module in **Depends on** is `DONE`.

| Module | Name | Depends on | Status | Tasks done | Test cases passing | Agent/session | Branch | Last update | Merge commit |
|---|---|---|---|---|---|---|---|---|---|
| M00 | [Foundation and shared contracts](../plan/M00-foundation.md) | none | DONE | 8/8 | 42/42 | claude-code (opus-5.5) | module/M00-foundation | 2026-12-05 | e7dfcd3 |
| M01 | [Capture SDK (`telltale-sdk`)](../plan/M01-capture-sdk.md) | M00 | DONE | 7/7 | 44/44 | wave-1 agent (opus-5.5) | module/M01-capture-sdk | 2026-12-05 | f18ed34 |
| M02 | [Model proxy and replay](../plan/M02-proxy-replay.md) | M00 | DONE | 4/4 | 19/19 | wave-1 agent (opus-5.5) | module/M02-proxy-replay | 2026-12-05 | 44c9a2c |
| M03 | [Ingest and storage](../plan/M03-ingest-storage.md) | M00 | DONE | 6/6 | 30/30 | wave-1 agent (opus-5.5) | module/M03-ingest-storage | 2026-12-05 | 71336ec |
| M04 | [Sensor engine and deterministic sensors](../plan/M04-sensor-engine.md) | M00 | DONE | 7/7 | 36/36 | wave-1 agent (opus-5.5) | module/M04-sensor-engine | 2026-12-05 | 1764bc3 |
| M05 | [Decision model service](../plan/M05-decision-model.md) | M00 | DONE | 5/5 | 22/22 | wave-1 agent (opus-5.5) | module/M05-decision-model | 2026-12-05 | d553827 |
| M06 | [Decision-model sensors](../plan/M06-model-sensors.md) | M04 (engine, contract), M05 (decide API + client) | DONE | 4/4 | 21/21 | wave-2 agent (opus-5.5) | module/M06-model-sensors | 2026-12-05 | 33e1994 |
| M07 | [Scanner: discovery and naming](../plan/M07-scanner-discovery.md) | M00 | DONE | 6/6 | 28/28 | wave-1 agent (opus-5.5) | module/M07-scanner-discovery | 2026-12-05 | 34662f9 |
| M08 | [Scanner: patch, verify and diff scans](../plan/M08-scanner-patch-diff.md) | M01 (SDK to verify spans), M07 (graph, repo model, manifest) | DONE | 6/6 | 29/29 | wave-2 agent (opus-5.5) | module/M08-scanner-patch-diff | 2026-12-05 | 7b14a8a |
| M09 | [Server API and live pipeline](../plan/M09-server-api.md) | M03, M04 (M06 is picked up automatically via the sensor registry when installed) | DONE | 5/5 | 21/21 | wave-2 agent (opus-5.5) | module/M09-server-api | 2026-12-05 | b7d4f08 |
| M10 | [Dashboard UI](../plan/M10-dashboard.md) | M09. *Soft:* T01–T03 can start after M00 using mocks generated from `core/api/openapi.yaml`. | DONE | 7/7 | 21/21 | wave-2 agent (opus-5.5) | module/M10-dashboard | 2026-12-06 | 1cea803 |
| M11 | [Claude Code bridge](../plan/M11-claude-code-bridge.md) | M03 (`/ingest/hook`) | DONE | 6/6 (T06 stretch shipped, D-06) | 27/27 | wave-2 agent (opus-5.5) | module/M11-claude-code-bridge | 2026-12-05 | e3d182b |
| M12 | [Demo targets and scenarios](../plan/M12-demo-targets.md) | M02 (proxy, record/replay) | DONE | 5/5 | 18/18 (2 replaced D-12/D-13, 1 invalid) | wave-2 agent (opus-5.5) | module/M12-demo-targets | 2026-12-05 | baaee51 |
| M13 | [Demo orchestrator and demo app](../plan/M13-demo-app.md) | M06, M08, M09, M10, M11, M12 | DONE | 6/6 | 24/24 | wave-4 agent (opus-5.5) | module/M13-demo-app | 2026-12-08 | 25a0195 |
| M14 | [Evals and benchmarks](../plan/M14-evals.md) | M00 for the harness (T01). Each suite task lists the module it needs. | DONE | 6/6 | 18/18 | wave-3 agent (opus-5.5) | module/M14-evals | 2026-12-11 | 5af5b4c |
| M15 | [Release and submission](../plan/M15-release.md) | all modules (M00–M14) | DONE | 4/4 | 9/9 | wave-5 agent (opus-5.5) | module/M15-release | 2026-12-11 | d1bfaaf (tag v0.1.0) |
| D01 | [Demo experience (D-23)](../plan/D01-demo-experience.md) | M10, M13, M14 | DONE | 4/4 | 8/8 | wave-5 agent (opus-5.5) | feature/D01-demo-experience | 2026-12-11 | bbde95f (+732d586) |
| H03 | [Harness hardening (week-2 rubric gaps)](../plan/H03-harness-hardening.md) | M07, M08, M14, H02 | DONE | 7/7 | 19/19 | wave-6 agent (opus-5.5) | followup/H03-harness | 2026-12-16 | 1c8edc8 |
| W01 | [Week-1 playbook docs + evidence map](../plan/W01-week1-docs.md) | M15 | DONE | 3/3 | 4/4 | wave-7 agent (opus-5.5) | feature/W01-week1-docs | 2026-12-14 | 6b9103a |
| E01 | [Week-3 agent evals (scanner)](../plan/E01-agent-evals.md) | M14, H02; soft H03 | DONE | 6/6 | 9/9 | wave-7 agent (opus-5.5) | feature/E01-agent-evals | 2026-12-16 | 3e22006 |
| H01 | [Detection hardening (follow-up, D-19)](../plan/H01-detection-hardening.md) | M04, M05, M06, M14 | DONE | 6/6 | 21/21 | wave-4 agent (opus-5.5) | followup/H01-detection-hardening | 2026-12-11 | aa41c11 |
| H02 | [Sensor accuracy (follow-up, D-22)](../plan/H02-sensor-accuracy.md) | H01, M14 | DONE | 4/4 | 9/9 | wave-5 agent (opus-5.5) | followup/H02-sensor-accuracy | 2026-12-11 | 68c113c |

Status values: `TODO`, `IN PROGRESS`, `BLOCKED` (add reason), `DONE`.

## Totals

- Modules: 16
- Tasks: 92
- Subtasks and acceptance items: 402
- Test cases: 409
