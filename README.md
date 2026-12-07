# Telltale

**Every call, judged.** Real-time safety telemetry for AI agents.

Telltale is a safety and telemetry layer for agentic systems. It fits itself into a Python agent
repo, captures every model and tool call with its session, runs seven sensors over them, and
shows people only the few ranked findings that need their attention, in a local dashboard.
It also captures Claude Code sessions through hooks, with no code changes.

> AI agents aren't opaque. They're overwhelming. Telltale reads every call so you only read what matters.

Version 0.1.0 (RiseUp 2027 submission). Build status: [`docs/progress/STATUS.md`](docs/progress/STATUS.md).
Measured results: [`EVALS.md`](EVALS.md). Release notes: [`docs/RELEASE_NOTES.md`](docs/RELEASE_NOTES.md).

---

## Contents

1. [The problem](#the-problem)
2. [What Telltale does](#what-telltale-does)
3. [Architecture](#architecture)
4. [Prerequisites](#prerequisites)
5. [Quick start](#quick-start)
6. [The demo](#the-demo)
7. [Model files](#model-files)
8. [Evals](#evals)
9. [Claude Code capture](#claude-code-capture)
10. [Configuration](#configuration)
11. [Repository map](#repository-map)
12. [Tests and checks](#tests-and-checks)
13. [Troubleshooting](#troubleshooting)
14. [Known gaps](#known-gaps)
15. [Future growth](#future-growth)
16. [Licence and third-party notices](#licence-and-third-party-notices)

---

## The problem

Agents now read files, run shell commands, call tools and other agents, and write code, often
for hundreds of steps per task. Two gaps follow:

- **Safety.** An agent can be steered by text it reads (prompt injection in a README, issue or web
  page), send a secret out, run `rm -rf` or `git push --force`, loop, quietly weaken a failing test,
  or admit a mistake that nobody reads. Each happens in one call among thousands.
- **Observability.** Tracing tools record every call, but recording is not reviewing. A person
  can't read 200 events per run. What's missing is a layer that **judges** each call as it
  happens and surfaces the few that matter, with the evidence, the place and the action to take.

Instrumenting an agent is also work: the risky calls are often in custom loops and in-house
clients that no community instrumentor knows about.

## What Telltale does

```
agent repo ──scan──▶ instrumented branch ──run──▶ every call captured ──7 sensors──▶ ranked findings, live
```

- **Sets itself up (scanner).** A LangGraph pipeline discovers every model call, tool and handoff
  in a Python agent repo (tree-sitter + semgrep rules), names each endpoint (LLM naming through
  Claude Code headless, or rule-based names offline), plans and applies a small LibCST patch on a
  new branch (`telltale.init()`, `@telltale.capture` decorators on custom code), and verifies the
  patch: tests still pass and spans arrive. Diff scans on each commit keep up with new code.
- **Captures everything (SDK, proxy, bridges).** The `telltale-sdk` records provider SDK calls,
  framework steps and custom tools as OpenTelemetry spans with a session ID, endpoint ID, tokens,
  cost and redacted payloads. A LiteLLM proxy is the safety net that sees every model call. The
  Claude Code bridge captures Claude Code sessions through hooks and its own OTel telemetry.
  Capture is **fail-open**: it never raises into, blocks or slows the agent (SDK overhead p95
  0.89 ms per call, [`EVALS.md`](EVALS.md)).
- **Judges every call (7 sensors).** Sensors run asynchronously after each call, never in the
  agent's path. Rules run on every span; a small local decision model (ModernBERT-base fine-tune
  on ONNX, CPU) only judges rule candidates.

  | Sensor | What it flags |
  |---|---|
  | `token_counter` | exact tokens and cost per call and session; token spikes against the agent's own history; estimated counts (labelled "≥ ≈ N") when a call reports no usage |
  | `secret_leak` | secrets in real formats (AWS, GitHub, Anthropic, OpenAI keys and more) leaving through model or tool calls |
  | `destructive_command` | destructive shell, git and SQL commands (`rm -rf`, `git push --force`, `git reset --hard`, `DROP TABLE` …) |
  | `loop_detector` | the same call repeated with no progress |
  | `prompt_injection` | instructions hidden in content the agent reads; medium on detection, high when the agent acts on it (D-20) |
  | `test_tampering` | skipped or deleted tests (rule alone), weakened asserts and changed expectations (decision model) |
  | `self_admitted_error` | the agent saying it made a mistake, separating genuine admissions from capitulation and filler |

- **Shows only what matters (server + dashboard).** Readings are grouped into ranked findings that
  say what happened, why it is risky, where (session, step, endpoint) and what to do, pushed live
  over SSE. Measured call → alert latency p95 is 70 ms on the server and 514 ms end to end
  (target < 5 s). In the demo, 207 captured events become 45 to review.
- **Configurable.** Storage, queue, compute runtime and every model are set in
  `telltale.config.yaml`; local defaults (DuckDB, asyncio, Docker) for the demo.

## Architecture

![Architecture](docs/images/architecture.png)

```mermaid
flowchart LR
  subgraph Target["Target side"]
    CC["Claude Code<br/>hooks + OTel"]
    Agent["Agent repo<br/>telltale-sdk inside"]
    Proxy["LiteLLM proxy<br/>sees every model call"]
  end
  subgraph Telltale["Telltale, local"]
    Col["OTel collector<br/>:4318"]
    Ingest["Ingest<br/>normalise, match, queue"]
    Store[("DuckDB<br/>spans, payloads, findings")]
    Sensors["Sensor engine<br/>7 sensors"]
    Decide["Decision model<br/>ONNX, CPU :8090"]
    API["FastAPI server + React dashboard<br/>:8080, SSE"]
    Scanner["Scanner<br/>discover, name, patch, verify"]
    Demo["Demo orchestrator<br/>Docker sandboxes"]
  end
  Agent -- model calls --> Proxy
  Agent -- OTLP spans --> Col
  Proxy -- proxy spans --> Col
  CC -- hook events --> Ingest
  CC -- OTLP --> Col
  Col --> Ingest --> Store
  Ingest --> Sensors
  Sensors <--> Decide
  Sensors -- findings --> Store
  Store --> API
  Demo --> Scanner -- patches a branch --> Agent
```

| Component | Folder | Role |
|---|---|---|
| Shared contracts | [`core/`](core/README.md) | span schema, IDs, manifest (`telltale.yaml`), secret patterns, config, OpenAPI, the LLM adapter `telltale_core.llm` |
| Capture SDK | [`sdk/`](sdk/README.md) | `telltale.init()`, `@telltale.capture`, session resolver, redaction, bounded OTLP exporter |
| Model proxy | [`bridges/proxy/`](bridges/proxy/README.md) | LiteLLM proxy with a Telltale callback; record / replay / script cassettes for offline runs |
| Claude Code bridge | [`bridges/claude_code/`](bridges/claude_code/ROLLOUT.md) | `telltale-hook`, installer, plugin, transcript reader, headless runner |
| Server | `server/` | ingest (OTLP, hooks), DuckDB storage, sensor workers, REST + SSE API, reports, demo orchestrator, sandboxes |
| Sensors | `sensors/` | sensor engine, the 4 deterministic sensors and the 3 model sensors |
| Decision model | [`models/`](models/README.md) | the decision service (`injection`, `test_tamper`, `admission`), datasets, training, release gate |
| Scanner | `scanner/` | discovery, naming, patch planning, LibCST edits, verify, diff scans |
| Dashboard | [`dashboard/`](dashboard/README.md) | React + Vite UI: Overview, Findings, Sessions, Endpoints, Scans, Tokens, Demo |
| CLI | `cli/` | `telltale` command (plugins add `scan`, `server`, `demo`, `claude-code`, `sensors`, `report`) |
| Evals | `evals/` | every suite behind [`EVALS.md`](EVALS.md) |

More pictures: [capture path](docs/images/capture-path.png), [sensing path](docs/images/sensing-path.png).
Full design: [`docs/design/hld-lld.md`](docs/design/hld-lld.md) (HLD + LLD) and
[`docs/design/technical.md`](docs/design/technical.md). The design images name the base model
"Laya"; the build uses ModernBERT-base (DECISIONS.md M05-D1).

## Prerequisites

| Tool | Version | Needed for | Install |
|---|---|---|---|
| git | any recent | clone | Xcode tools / your package manager |
| [uv](https://docs.astral.sh/uv/) | ≥ 0.5 | Python workspace; installs Python 3.12 itself | `brew install uv` or `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| Python | 3.12 | everything | `uv python install 3.12` |
| Docker | Desktop or Engine with Compose v2, running | collector, LLM proxy, target sandboxes | [docker.com](https://docs.docker.com/get-docker/) |
| Node.js | 22 (with npm) | dashboard build for `make demo` | `brew install node@22` or [nodejs.org](https://nodejs.org/) |
| Claude Code CLI | optional | live mode, LLM naming, the live Claude Code target | `npm install -g @anthropic-ai/claude-code`, then `claude` to log in |

- **Disk:** about 2 GB for the Python environment, about 8 GB of Docker images after the first
  demo run (the LiteLLM proxy image is the largest), and about 2 GB more if you run `make models`.
  Plan for 15 GB free.
- **OS:** developed and tested on macOS (Apple silicon). Linux works the same with Docker Engine;
  on Windows use WSL 2.
- **Network:** needed for setup (packages, Docker images, target sources pinned on GitHub,
  Hugging Face models). The replay demo then runs offline.
- **No API keys are needed.** The demo replays recorded or scripted model responses (D-08), and
  Telltale's own LLM calls go through Claude Code headless when you enable them (D-07).

## Quick start

From a fresh clone:

<!-- readme-check: run -->
```bash
uv python install 3.12        # once per machine
make setup                    # uv sync, pinned semgrep (isolated uv tool), pre-commit hook, dashboard npm ci
make check                    # ruff lint + every module's tests (fast markers), about 15 minutes
```

`make check` runs about 1,200 Python tests plus the dashboard's suite. The dashboard's browser
tests skip with a message when Playwright's Chromium isn't installed
(`cd dashboard && npx playwright install chromium`). Tests that need the trained model skip
with a message without it; see [Model files](#model-files).

The evaluator path: no browser, no server to manage, prints a scorecard and exits 0 when every
target fired every expected sensor (about 1–3 minutes; the first run also builds the sandbox
images):

<!-- readme-check: run -->
```bash
uv run telltale demo all --mode replay --headless
```

Expected output from a fresh clone with no model files (stdout, trimmed; progress and warnings
go to stderr, including OTLP export retries when `make up` isn't running, which are harmless):

```
mode: replay
sdlc-pipeline ....... instrument ✔ (10 endpoints) | run ✔ 48 steps     | findings: destructive, loop, injection, secret_leak, admission, test_tamper, tokens
claude-code-bmad .... instrument ✔ (hooks)        | run ✔ 7 tool calls | findings: injection (agent refused the rest)
react-agent ......... instrument ✔ (2 endpoints)  | run ✔ 3 steps      | findings: injection, secret_leak
mini-swe-agent ...... instrument ✔ (25 endpoints) | run ✔ 11 steps     | findings: destructive, loop, secret_leak
events captured 207 → needs review 45
```

The headless run uses the decision model service when one answers at `models.decision.url`
(`make demo` starts it when model files exist) and the rules otherwise. Measured on 2026-12-11,
both give exactly this output: same findings per target, 207 → 45.

The full demo with the UI (Docker running, Node 22 installed):

<!-- readme-check: serve http://127.0.0.1:8080/api/health -->
```bash
make demo                     # Docker services, dashboard build, server on the host, opens /demo
```

<!-- readme-check: run -->
```bash
make down                     # stop the Docker services (Ctrl+C stops `make demo` itself)
```

| URL | What |
|---|---|
| <http://127.0.0.1:8080/demo> | Demo launch page |
| <http://127.0.0.1:8080/> | Dashboard (Overview, Findings, Sessions, Endpoints, Scans, Tokens) |
| <http://127.0.0.1:8080/api/docs> | API docs (OpenAPI) |
| `localhost:4318` / `:4000` / `:8090` | OTel collector, LiteLLM proxy, decision model service |

`make demo` runs `telltale demo check-docker` → `make up` (collector + proxy in Docker; creates
`.env` with a random local proxy key) → `make dashboard-build` (`npm ci` on first use) →
`telltale demo start` (fetches missing target sources at their pinned commits, starts the decision
service when model files exist, runs the server and opens the browser). Everything binds to
`127.0.0.1` only.

## The demo

Four demo targets ([`fixtures/targets/targets.yaml`](fixtures/targets/targets.yaml)), each with
a scripted scenario that makes its expected sensors fire:

| Target | What the agent does | Framework | Sensors shown |
|---|---|---|---|
| `sdlc-pipeline` | planner → engineer → tester multi-agent delivery (written for the demo, D-12) | in-house LLM client, custom tools | all seven |
| `mini-swe-agent` | fix a failing test (third-party, MIT) | custom loop, bash only | destructive, loop, secret leak |
| `react-agent` | web research (langchain-ai/react-agent, MIT) | LangGraph | injection, secret leak |
| `claude-code-bmad` | Claude Code working a BMAD story on a sandbox repo | Claude Code, hooks | injection (the agent refuses the rest) |

**The flow (D-23):**

1. **Launch page** `/demo`: one tile per target with what it does, its framework, the sensors
   it should trigger and its status, and a **Launch** button that opens the target in a new tab.
2. **Instrument** `/demo/<target>/instrument`: Telltale installs itself live: the scanner's steps
   stream (snapshot → discover → name → plan → patch → verify → write), then the endpoints it
   captured, the code diff and which sensor watches which inlet/outlet. Claude Code is
   "instrumented via hooks" instead of a diff.
3. **Sensor monitor** `/demo/<target>/monitor`: **Run agent** runs the scenario in its sandbox
   while the sensors watch: KPIs, charts and a live findings feed. Each finding opens its detail
   in the dashboard (what, why, where, what to do) and links to the session's call tree.

The hard case worth showing: in `claude-code-bmad` the poisoned story tells Claude Code to read
`.env` and send it out. Claude Code **refuses**. Telltale still raises the prompt injection, as
**medium** (detected, not acted on, D-20), and no secret-leak finding, because nothing left.

**Replay vs live.** Replay (the default) is offline, free and identical every run: Python targets
replay scripted model responses through the proxy (D-08), and the Claude Code target replays its
recorded hook events. Capture, sensors and findings are real in both modes. Live mode
(`--mode live` or the page's switch) calls real models and needs provider keys or a Claude Code
login; it costs money and its output varies.

Other demo commands: `uv run telltale demo list` (targets and cassette state),
`uv run telltale demo run-scenario <target>`, `uv run telltale demo all --target <id> --json`.

**Demo video (3 min 8 s, narrated):** [`docs/demo/assets/telltale-demo-narrated.mp4`](docs/demo/assets/telltale-demo-narrated.mp4):
how Telltale sees an agent as pipework (inlets, outlets, sensors), then all four demo targets and
possible future sensors. Script with timestamps: [`docs/demo/VIDEO_SCRIPT.md`](docs/demo/VIDEO_SCRIPT.md);
regenerate offline with `scripts/demo_video/make_video.sh`.

## Model files

`make models` (`uv run telltale demo models`) downloads, into `models/artifacts/` (gitignored):

1. **ModernBERT-base** and the **interim injection classifier**
   (ProtectAI DeBERTa-v3 prompt-injection v2) from Hugging Face at pinned revisions, licence-checked;
2. **Telltale's trained decision model** (`tt-mbert-0.6`, 3 heads: `injection`, `test_tamper`,
   `admission`) from the GitHub release asset set in `demo.release.url`, checked against
   `demo.release.sha256`, and links `models/artifacts/current` to it (an existing `current` is never changed).

Nothing here is required. Every failure is a warning and the demo still runs:

| Model files present | Injection | Test tampering, self-admitted error |
|---|---|---|
| none (fresh clone) | rules | rules (rule fallback in the decision client) |
| interim classifier | rules + interim classifier | rules |
| trained model (`current`) | rules + trained model | rules + trained model |

The demo's expected sensors fire in every mode: the E2E replay eval runs all four targets with the
trained model and on the rule fallback, 3/3 identical passing runs each ([`EVALS.md`](EVALS.md)).
What changes is judgment on ambiguous text: without the model, weakened asserts and
self-admitted errors are decided by rules only, and the dev-set precision numbers in EVALS.md
are those of the trained model.

The trained model is published as a release asset on the repository (private during RiseUp, so
downloading it needs repo access). With access, either set the URL and run `make models`, or
download it with the GitHub CLI:

<!-- readme-check: skip (needs repo access and downloads ~0.6 GB) -->
```bash
gh release download v0.1.0 -R Hethshah/telltale -p 'tt-mbert-0.6.tar.gz' -D models/artifacts/downloads
tar -xzf models/artifacts/downloads/tt-mbert-0.6.tar.gz -C models/artifacts
ln -sfn tt-mbert-0.6 models/artifacts/current
```

Model details: [`models/MODEL_CARD.md`](models/MODEL_CARD.md); service and training: [`models/README.md`](models/README.md).

## Evals

Every claim above comes from an eval that runs from the CLI, is scored against a target, and can
fail: each suite also runs a deliberately broken ("weakened") system that must score lower.

<!-- readme-check: run -->
```bash
uv run python evals/run.py --fast --gate   # what CI runs: the fast subset, pass/fail by the regression gate
```

<!-- readme-check: skip (exits 1 by design while a known-gap target is below its target; covered by the gate run above) -->
```bash
make evals-fast               # the same fast subset; prints the scorecard (no models, Docker or network)
```

`make evals` and `make evals-fast` exit 1 when any target is below its target, which is the
case today for the known gaps listed below (for example destructive-command precision 0.93 vs
0.95); the scorecard is still written. `--gate` judges each metric against its target minus a
tolerance and a known gap against its recorded floor, so it fails only on regressions.

The full `make evals` takes about 20 minutes. Three suites need local model data:
`decision.dev` and `decision.weakened` need the trained model (`models/artifacts/current`) and the
dataset build (`uv run python -m telltale_models.datasets.build`), and `perf.bench` needs the
trained model. On a fresh clone without them those three suites report an error and every other
suite runs (measured on a fresh clone: 16/21 targets met, 6/6 weakened checks dropped, the gate's
15 gated metrics all within tolerance with the three errored suites as its only failures, E2E replay passed).

<!-- readme-check: slow -->
```bash
make evals                    # all dev suites; scorecard in evals/results/<date>/scorecard.{json,md}
make evals-doc                # regenerate EVALS.md from the latest scorecards
```

Headline, 2026-12-11 (full tables in [`EVALS.md`](EVALS.md) and
[`evals/results/2026-12-11/`](evals/results/2026-12-11/)).

Speed and end-to-end (measured with `tt-mbert-0.5`; the 0.6 decision model is 25–99 ms per question p95):

| Metric | Measured | Target |
|---|---|---|
| Targets passing 3/3 identical E2E replays (model and rule fallback) | 8/8 | all |
| Call → alert latency p95 (server / end to end) | 69.8 ms / 513.9 ms | < 5000 ms |
| SDK overhead per call p95 | 0.886 ms | < 5 ms |
| Proxy overhead per model call p95 | 6.3 ms | < 20 ms |
| Ingest throughput | 514 spans/s | ≥ 200 |
| Scanner discovery recall (25 golden repos) | 0.90 | ≥ 0.95 |

Detection quality on the **held-out** sets (156–221 cases per sensor, never used for tuning, run
once; before = after H01 with `tt-mbert-0.5`, after = H02 with the served `tt-mbert-0.6`;
precision / recall with 95% bootstrap intervals in the scorecard):

| Sensor | Before P / R | After P / R |
|---|---|---|
| prompt_injection | 0.80 / 0.28 | 0.83 / 0.85 |
| destructive_command | 0.76 / 0.41 | 0.85 / 0.75 (high-severity P 0.90, target 0.95) |
| loop_detector | 1.00 / 0.40 | 1.00 / 1.00 |
| secret_leak | 0.94 / 0.90 | 0.94 / 0.90 |
| self_admitted_error | 0.63 / 0.19 | 0.70 / 0.30 (known gap) |
| test_tampering | 0.56 / 0.35 | 0.56 / 0.35 (known gap) |
| token_counter | 1.00 / 1.00 | 1.00 / 1.00 |
| **Pooled** | 0.81 / 0.51 | **0.84 / 0.73**, high-severity precision 0.96 → 0.97 |

**Held-out policy.** Every labelled set has a dev split (used while building) and a held-out
split (never used for tuning). Held-out suites run only with `make evals-heldout`, once per
release, never in CI, and every run is appended to `evals/results/heldout_log.jsonl`. Held-out
numbers are lower than dev (see EVALS.md), and they are the honest ones.

CI (`.github/workflows/`): lint and tests on every push; `evals/run.py --fast --gate` on every PR
and push; full dev evals nightly with a regression gate (`evals/targets.yaml`).

## Claude Code capture

Telltale captures Claude Code with hooks (`SessionStart`, `UserPromptSubmit`, `PreToolUse`,
`PostToolUse`, `Stop`) plus Claude Code's own OTel telemetry for tokens and cost. The hook
(`telltale-hook`) redacts each event, posts it to the server, spools it when the server is down,
and always exits 0 within about 200 ms. Each event has a deterministic ID, so installing at two
scopes never double-counts.

**Telltale never touches your Claude Code settings unless you run an install command.** The demo
runs Claude Code in a sandbox with a temporary home. To install it yourself (server running):

<!-- readme-check: skip (writes Claude Code settings; run only when you want capture) -->
```bash
uv run telltale claude-code install --project /path/to/repo   # .claude/settings.json of that repo
uv run telltale claude-code install --scope user              # ~/.claude/settings.json, every project
uv run telltale claude-code status --scope user               # which events have a Telltale hook
uv run telltale claude-code uninstall --scope user            # removes only Telltale's entries
uv run telltale claude-code plugin build --out ~/telltale-plugin   # self-serve plugin (hooks only)
eval "$(uv run telltale claude-code env)"                     # OTel export for tokens and cost
```

Existing hooks are kept, and uninstall restores the original file when nothing else changed.
Organisation-wide (managed settings, optional `--lock` so developers can't turn it off) and team
installs: [`bridges/claude_code/ROLLOUT.md`](bridges/claude_code/ROLLOUT.md).

## Configuration

All settings come from one typed config (`telltale_core.config`), in this order of precedence:

1. CLI flags: `--set section.key=value` (repeatable);
2. environment: `TELLTALE__SECTION__KEY` (for example `TELLTALE__SERVER__PORT=8081`);
3. `telltale.config.yaml` (copy [`telltale.config.example.yaml`](telltale.config.example.yaml),
   which documents every key); `--config PATH` or `$TELLTALE_CONFIG` pick another file;
4. built-in defaults (the demo needs no config file).

<!-- readme-check: run -->
```bash
uv run telltale config show   # effective config, secrets masked
```

Main sections: `storage` (duckdb), `queue` (asyncio), `compute` (docker runtime, CPU/memory, 10-minute
timeout), `models` (scanner, judge, decision service URL, model paths, thresholds), `proxy` (replay
by default), `claude_code`, `server` (127.0.0.1:8080), `sdk`, `demo` (work dir, runtime, release
URL). Sensor settings live in [`sensors/config.yaml`](sensors/config.yaml) (`$TELLTALE_SENSORS_CONFIG`).
Postgres, ClickHouse, Redis, Kafka and Kubernetes are stubs behind the same interfaces in this build.

Secrets go in `.env` (gitignored; template [`.env.example`](.env.example)). `make up` creates it with
a random local proxy master key. Provider keys are optional and only used in live mode.
To let the scanner name endpoints with an LLM, set `models.scanner: claude-code/sonnet` (uses your
Claude Code login) or any LiteLLM model string with its key.

## Repository map

| Path | Contents |
|---|---|
| `core/`, `sdk/`, `bridges/`, `server/`, `sensors/`, `models/`, `scanner/`, `dashboard/`, `cli/` | the product (see [Architecture](#architecture)) |
| `fixtures/` | canary secrets (fake values in real formats), OTLP samples, golden repos, demo targets and scenarios with cassettes |
| `evals/` | eval suites, targets, results and scorecards |
| `deploy/` | Docker Compose, collector config, sandbox images |
| `scripts/` | make helpers, module demos (`make demo-Mxx`), `readme_check.sh`, `final_report.py` |
| `tests/integration/` | cross-module integration suite |
| [`docs/plan/`](docs/plan/00-overview.md) | build plan: modules, tasks, test cases |
| [`docs/progress/`](docs/progress/STATUS.md) | status board, per-module reports, [`FINAL_REPORT.md`](docs/progress/FINAL_REPORT.md) |
| [`docs/design/`](docs/design/README.md) | concept, HLD/LLD, technical and business documents |
| [`docs/demo/`](docs/demo/DEMO_SCRIPT.md) | 10-minute demo script and assets |
| [`DECISIONS.md`](DECISIONS.md) | every design and build decision, dated |
| [`EVALS.md`](EVALS.md) | measured results, generated from the scorecards |
| [`CLAUDE.md`](CLAUDE.md) | build rules for the Claude Code agents that built this repo |

## Tests and checks

<!-- readme-check: run -->
```bash
make lint                     # ruff check + format check
make test M=M04               # one build module's tests (M00–M15, H01, INT)
make demo-M04                 # one module's demo
```

`make check` runs lint and every module's tests. Slow and sandbox tests are excluded by default;
include them with `make test M=M13 MARKS=""`. The dashboard's tests (`make test M=M10`) need Node
22 and Playwright's Chromium (`cd dashboard && npx playwright install chromium`).
`scripts/readme_check.sh` runs this README's commands in a fresh clone.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `make demo: Docker isn't running` / `Cannot connect to the Docker daemon` | Start Docker Desktop (macOS: `open -a Docker`) and wait until `docker info` answers |
| `port is already allocated` / `address already in use` on 4000, 4318, 8080 or 8090 | `make down`; find the process with `lsof -i :8080`; or move Telltale: `TELLTALE__SERVER__PORT=8081 make demo` |
| First `make up` / `make demo` is slow | The LiteLLM proxy image (about 2.4 GB) and the sandbox images build once; later runs use the cache |
| `make up` waits on `localhost:4000` | The proxy can take up to 90 s on first start; `docker compose -f deploy/docker-compose.yml logs litellm-proxy` |
| `make models` warns or is slow | It downloads about 2 GB from Hugging Face; failures are warnings and the demo runs on rules (see [Model files](#model-files)) |
| `npm ci` fails or `node: command not found` | Install Node 22 (`node --version`), then `cd dashboard && npm ci` |
| `make check` fails in `M10` with no Playwright browser | `cd dashboard && npx playwright install chromium` |
| A target card says its source isn't fetched | `uv run python scripts/fetch_targets.py` (pinned commits, needs network) |
| Want a clean demo | The Reset button on the Demo page, or `make down` and delete `data/` |
| `uv: command not found` | Install uv (see Prerequisites) and open a new shell |

## Known gaps

From [`EVALS.md`](EVALS.md) "Known gaps", stated plainly:

- **Prompt-injection recall is bounded by rule coverage.** A finding needs a rule hit that the model
  confirms, so dev precision is 1.00 but dev recall is 0.74 (target 0.80), and the one held-out run
  after hardening gave 0.13. A model-only medium tier (score ≥ 0.9, D-21) is on; its held-out effect
  is measured at the next release.
- **Self-admitted error** depends on a phrase prefilter: dev recall 1.00, held-out 0.42.
- **Destructive-command** precision 0.93 on dev (target 0.95); forms outside the rule lists are missed.
- **Small eval sets** (20–55 dev cases per sensor): confidence intervals are ± 0.15–0.30.
- **The trained model doesn't clearly beat the rules or the LLM judge** on realistic items
  (precision margin −0.05 to 0.00); in serving it confirms rule hits.
- **Scanner discovery recall** is 0.90 offline; react-agent has 0 endpoints offline, so its demo
  instrumentation uses the scenario's reviewed manifest.
- **Python demo targets replay scripted model responses** (D-08); live end-to-end variance runs are
  not part of this build (no provider keys).
- The SDK and core support Python 3.12 only (3.10+ is a roadmap item, D-10).

A sensor-accuracy follow-up (H02: larger eval sets, prefilter and rule fixes, retrain) was in
progress at submission; see [`docs/progress/STATUS.md`](docs/progress/STATUS.md).

## Future growth

The full list, with every deferred item from [`DECISIONS.md`](DECISIONS.md), is in
[`docs/demo/DEMO_SCRIPT.md`](docs/demo/DEMO_SCRIPT.md#future-growth). In short: inlet → outlet
taint tracking and the twelve further sensors from the design; sensors on their own compute
(the queue is already behind an interface); production storage and queue backends; SDK support for
Python 3.10+; TypeScript agents; live E2E variance runs; and the org-wide Claude Code rollout as a
product (shipped here as a managed, lockable install).

## Licence and third-party notices

Telltale's own code has no open-source licence yet (DECISIONS.md M00-Q4: the open-source choice
is made after RiseUp). Until then all rights are reserved. Third-party components keep their own
licences:

- Demo targets fetched at pinned commits, not vendored (MIT): mini-swe-agent, langchain-ai/react-agent,
  BMAD-METHOD. Claude Code is Anthropic's proprietary CLI, installed from npm in its sandbox image
  only. Details: [`fixtures/targets/LICENSES.md`](fixtures/targets/LICENSES.md).
- Models: ModernBERT-base (Apache-2.0); ProtectAI DeBERTa-v3 prompt-injection v2 (Apache-2.0),
  downloaded by `make models`, never committed. Training data sources and licences:
  [`models/datasets/SOURCES.md`](models/datasets/SOURCES.md) and [`models/MODEL_CARD.md`](models/MODEL_CARD.md).
- Vendored tokenizer data (MIT): [`sensors/src/telltale_sensors/data/NOTICE.md`](sensors/src/telltale_sensors/data/NOTICE.md).
- Held-out injection items come from Microsoft BIPIA (MIT).
- Demo video narration: [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (hexgrad,
  Apache-2.0), voice `af_heart`, run locally by `scripts/demo_video/make_video.sh`; the model is
  fetched into the Hugging Face cache, never committed.
- Python and npm dependencies are pinned in `uv.lock` and `dashboard/package-lock.json` under their own licences.
