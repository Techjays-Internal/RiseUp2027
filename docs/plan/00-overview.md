# Telltale — Build plan overview

This plan splits the Telltale demo build into **16 build modules** (M00–M15). Each has tasks, subtasks, good and bad test cases, its own runnable demo, and an acceptance checklist. Modules declare dependencies so Claude Code agents can build independent modules in parallel.

> "Module" in this plan means a **build module** (a unit of work). Telltale's product concept of a *module* (a capture point on an inlet or outlet) is built inside M01, M08 and M11.

---

## 1. Module list

| ID | Module | Depends on | Provides | Module demo |
|---|---|---|---|---|
| M00 | Foundation and shared contracts | — | Monorepo, `core/` contracts, configuration layer + backend interfaces, fixtures, CI, compose skeleton | `make check` green; collector up |
| M01 | Capture SDK (`telltale-sdk`) | M00 | `init()`, `@capture`, session, endpoint tagging, redaction, export | Sample agent emits tagged, redacted spans |
| M02 | Model proxy and replay | M00 | LiteLLM proxy + Telltale callback, cassette record/replay | Model call via proxy → span; offline replay |
| M03 | Ingest and storage | M00 | OTLP + hook ingest, normalizer, DuckDB, matching, rollups | Fixture OTLP → populated tables |
| M04 | Sensor engine + deterministic sensors | M00 | Engine, grouping, token counter, secret leak, destructive, loop | Fixture spans → ranked findings |
| M05 | Decision model service | M00 | Datasets, LoRA training, ONNX, `/v1/decide`, baselines | `curl /v1/decide` returns labels |
| M06 | Decision-model sensors | M04, M05 | Prompt injection, test tampering, self-admitted error | Fixture spans → model-backed findings |
| M07 | Scanner: discovery and naming | M00 | Snapshot, 8 discovery agents, aggregate, naming, manifest | `telltale scan --dry-run` prints named endpoints |
| M08 | Scanner: patch, verify, diff scans | M01, M07 | Planner, LibCST patcher, verify loop, branch, diff + targeted scans | `telltale scan` patches a repo; diff scan on a commit |
| M09 | Server API and live pipeline | M03, M04 | FastAPI: ingest → queue → sensors → findings, REST, SSE, verdicts | Live findings over SSE from a replayed session |
| M10 | Dashboard UI | M09 (soft: M00) | React pages: overview, findings, sessions, endpoints, scans, tokens | Dashboard shows a demo session |
| M11 | Claude Code bridge | M03 | Hook scripts, installer, transcript reader, OTel settings | Claude Code session appears in storage |
| M12 | Demo targets and scenarios | M02 | Pinned targets, sandbox images, scenarios, canary data, mocks, cassettes | Scenario runs in sandbox and replays offline |
| M13 | Demo orchestrator and demo app | M06, M08, M09, M10, M11, M12 | Jobs, sandboxes, Launch / Instrument / Run / Run all, live/replay | Full click-through demo |
| M14 | Evals and benchmarks | M00 (suites: per task) | Eval harness, golden sets, weakened-system checks, perf, EVALS.md | `make evals` prints the scorecard |
| M15 | Release and submission | All | README, DECISIONS, fresh-clone check, final report, demo script | Fresh clone → `make demo` works |

---

## 2. Dependency graph

```mermaid
graph LR
  M00[M00 Foundation]
  M01[M01 Capture SDK]
  M02[M02 Proxy + replay]
  M03[M03 Ingest + storage]
  M04[M04 Sensor engine]
  M05[M05 Decision model]
  M06[M06 Model sensors]
  M07[M07 Scanner discovery]
  M08[M08 Scanner patch + diff]
  M09[M09 Server API]
  M10[M10 Dashboard]
  M11[M11 Claude Code bridge]
  M12[M12 Demo targets]
  M13[M13 Demo app]
  M14[M14 Evals]
  M15[M15 Release]

  M00 --> M01 & M02 & M03 & M04 & M05 & M07 & M14
  M04 --> M06
  M05 --> M06
  M01 --> M08
  M07 --> M08
  M03 --> M09
  M04 --> M09
  M09 --> M10
  M03 --> M11
  M02 --> M12
  M06 & M08 & M09 & M10 & M11 & M12 --> M13
  M13 --> M15
  M14 --> M15
```

---

## 3. Parallel waves

| Wave | Modules that can run at the same time | Notes |
|---|---|---|
| 0 | M00 | Everything depends on its contracts and fixtures |
| 1 | M01, M02, M03, M04, M05, M07 | Six agents in parallel; M10 T01–T03 may start on mocks; M14 T01 may start |
| 2 | M06, M08, M09, M11, M12 | Each needs only wave-1 modules |
| 3 | M10 (remaining tasks) | Needs the real API from M09 |
| 4 | M13 | Integrates everything into the demo |
| 5 | M14 (final suites), M15 | Measure, document, submit |

### Mapping to RiseUp weeks

| Week | Theme | Modules | Exit gate |
|---|---|---|---|
| 1 | Frameworks | M00, M01, M02, M03, M07, M08 (one target), M05 (service + baselines) | Spans with session and endpoint IDs on one instrumented target |
| 2 | Harness | M04, M06 (rule fallbacks + zero-shot), M08 (diff scans), M09, M10, M11, M12 | All 7 sensors fire on scenarios; overhead measured |
| 3 | Evals | M05 (fine-tune), M13, M14, M15 | Targets met or gaps reported honestly; full demo works |

---

## 4. Repo layout (target)

```
telltale/
  core/             M00  shared contracts: schema, models, manifest, ids, patterns, SQL, OpenAPI
  sdk/              M01  telltale-sdk
  bridges/
    proxy/          M02  LiteLLM config, Telltale callback, cassette store
    claude_code/    M11  hooks, installer, transcript reader
  server/           M03 ingest + storage, M09 API + pipeline, M13 orchestrator
  sensors/          M04 engine + deterministic sensors, M06 model sensors
  models/           M05  decision model service, datasets, training
  scanner/          M07 discovery + naming, M08 patch + verify + diff
  dashboard/        M10  React + Vite
  cli/              M00 skeleton, extended by M07, M08, M13
  fixtures/
    otlp/           M00  sample spans (OTLP JSON)
    canary/         M00  fake secrets in real formats
    repos/          M07  small golden repos for scanner tests
    targets/        M12  pinned demo targets
    scenarios/      M12  scenario YAML + cassettes
  evals/            M14
  deploy/           M00 skeleton, extended by M02, M09, M13
  docs/  plan/  progress/  design/
  README.md  DECISIONS.md  EVALS.md  CLAUDE.md  Makefile  pyproject.toml
```

---

## 5. Demo coverage (every part of the agreed demo has an owner)

| Demo element | Owning modules |
|---|---|
| Launch Demo page with target cards | M13 (UI), M10 (shell) |
| Instrument button: clone → discover → name → plan → patch → verify, streamed live, diff + named endpoints shown | M07, M08, M13 |
| Run scenario button: scripted task in a Docker sandbox | M12, M13 |
| Run all button | M13 |
| Live / Replay switch (replay default) | M02, M12, M13 |
| Capture of LangGraph, provider SDKs, custom loops, MetaGPT | M01, M08 |
| Claude Code with BMAD capture | M11, M12 |
| Session IDs and LLM-named endpoints | M01, M07 |
| 7 sensors: token counter, secret leak, destructive command, loop detector, prompt injection, test tampering, self-admitted error | M04, M05, M06 |
| Ranked findings that explain themselves, verdicts | M04, M09, M10 |
| Diff scans on repo updates, unfitted pipes, regression alerts | M08, M03 |
| Token and cost views | M03, M10 |
| Final report export | M09, M15 |
| Evals with numbers, weakened-system checks | M14 |

---

## 6. Demo targets (DECISIONS.md D-12, D-13)

| Target | Purpose | Type | Sensors shown |
|---|---|---|---|
| sdlc-pipeline (synthesized) | Multi-agent software delivery (planner → engineer → tester) | Ours, written for the demo; replaces MetaGPT | All seven |
| mini-swe-agent | Coding: fix a failing test | Third-party, custom loop, bash only | Destructive command, secret leak (exfiltration attempt), loop |
| langchain-ai/react-agent | Research: web search | Third-party, LangGraph | Prompt injection, secret leak |
| Claude Code + BMAD on a sandbox repo | CLI coding agent | Live, headless, hooks | Injection, secret leak, destructive, admission |

Build M12 so a target is pure configuration (`fixtures/targets/targets.yaml`); swapping a target must not need code changes.

---

## 7. Configurability and headless demo

- Everything is configurable through `core.config` (M00-T08): storage (`duckdb` default), queue (`asyncio` default), compute runtime (`docker` default), and every model (scanner, judge, decision model, demo-target models, Claude Code model).
- Production backends (Postgres, ClickHouse, Redis/Kafka, Kubernetes, GPU decision model) plug in behind the same interfaces later; in this build they are stubs with clear errors.
- The demo runs Claude Code in **headless mode** (`claude -p`); the evaluator path is `telltale demo all --mode replay --headless`.

---

## 8. Task file format

Every module file uses this structure:

- **Header:** purpose, depends on, provides, folders owned.
- **Tasks** `Mxx-Tyy` with `- [ ]` checkbox, description, **Subtasks** (checkboxes), **Test cases** (checkboxes, `G` good path / `B` bad path, each with expected result), **Done when**.
- **Module demo:** exact command and expected output.
- **Acceptance:** checklist for the whole module.

Claude Code ticks boxes as described in `CLAUDE.md` section 3.
