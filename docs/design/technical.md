# Telltale — Technical Document

Dec 5, 2026 · @Heth Shah

This document specifies how the Telltale demo build captures agent calls, senses risk, and proves it works, and how each part grows into production. Component-level design and diagrams live in the Technical Design (HLD & LLD) doc.

## Goals and constraints

The demo build must instrument a Python agent repo automatically, capture every model and tool call with its session, run seven sensors, and prove accuracy with numbers within three weeks. Architecture and diagrams: Doc.

**Goals**

1.  Instrument a target repo with no manual code: scan, name endpoints, patch a branch, verify.

2.  Capture inputs, outputs, tokens and session ID for every call, including frameworks Telltale has never seen.

3.  Sense risk with seven sensors and show ranked findings that explain themselves.

4.  Keep up with repo changes through diff scans.

5.  Demonstrate it end to end with one click, reproducibly.

6.  Measure everything: sensor precision and recall, coverage, attention reduction, overhead.

**Constraints**

| Constraint                                      | Effect on design                                                             |
|-------------------------------------------------|------------------------------------------------------------------------------|
| Three weeks to build (RiseUp 2027)              | Python only, monorepo, local run, reuse community instrumentors              |
| Evaluated headless on the participant's machine | One-command setup, CLI-runnable evals, replay mode, no GPU needed at runtime |
| Keys only in .env                               | Every setting is an environment variable; .env.example is complete           |
| Every run must produce a trace (RiseUp rule)    | Telltale traces its own scanner agents with the same schema                  |
| Traces contain secrets                          | Masking inside the target process; local storage and models                  |

**Configurable by design:** storage, queue, compute runtime and every model are configuration values behind interfaces, with local defaults (DuckDB, asyncio, Docker, CPU decision model). The demo runs Claude Code in headless mode (claude -p). The build plan for Claude Code (16 modules with tasks, tests and progress reports) is delivered as markdown files in the repo under docs/plan/ and docs/progress/.

## Capture coverage

Completeness comes from the low layers and structure from the high ones: every agent, known or unknown, ends in a provider SDK call or an HTTP request to a model API, so the proxy and provider-SDK layers catch 100% of model calls. Framework adapters add agent names, steps and handoffs.

| Layer            | How it hooks                                                                                | Targets                                                                                                     | Demo status                                                         |
|------------------|---------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------|
| L0 Proxy         | Base URL environment variable → LiteLLM proxy                                               | Any language, any SDK, raw HTTP                                                                             | Built and tested                                                    |
| L1 Provider SDKs | Patched at init() by community instrumentors                                                | OpenAI, Anthropic, LiteLLM                                                                                  | Tested in demo                                                      |
| L1 Provider SDKs | Same                                                                                        | Gemini, Bedrock, Mistral, Cohere, Ollama                                                                    | Enabled if installed; verify per SDK                                |
| L2 Frameworks    | Instrumentor or framework callback                                                          | LangGraph / LangChain, MetaGPT (via its provider calls)                                                     | Tested in demo                                                      |
| L2 Frameworks    | Same                                                                                        | CrewAI, OpenAI Agents SDK, Claude Agent SDK, AutoGen, LlamaIndex, Pydantic AI, Google ADK, smolagents, DSPy | Enabled where an instrumentor exists; verify coverage per framework |
| L3 Custom code   | Scanner adds @telltale.capture, with a generated parse= mapping for unknown response shapes | Hand-written loops, in-house clients, raw HTTP wrappers                                                     | Tested on one custom-loop target                                    |
| L4 CLI agents    | Hooks plus the agent's own OpenTelemetry export                                             | Claude Code                                                                                                 | Tested in demo                                                      |
| L4 CLI agents    | Same pattern                                                                                | Codex CLI and others                                                                                        | Later                                                               |

**What is captured per call:** session ID, endpoint ID and name, event type, provider and model, redacted input and output, tool name, arguments and result, input, output and cache tokens, latency, errors and retries, loop step, commit SHA.

**Coverage check:** coverage = proxy-seen model calls matched to an SDK span ÷ all proxy-seen model calls. Unmatched calls are unfitted pipes and trigger a targeted scan.

## Module behaviour

The module is the Telltale SDK plus whatever the scanner added to the repo. It must identify every call, group it into a session, name it, and mask secrets, without ever slowing or breaking the agent.

**Session IDs**

- Resolution order: framework-native ID (LangGraph thread_id, OpenAI Agents trace group, Claude Agent SDK session_id) → request context (X-Session-Id, telltale.session()) → Claude Code hook session_id → generated UUID per entry-point run.

- The scanner detects which source applies and writes it to telltale.yaml; the SDK records the source on every span.

- Propagation: context variable within a process; TELLTALE_SESSION_ID and traceparent to subprocesses and HTTP calls between services.

**Endpoint identity and naming**

- ID from file path and symbol path (not line numbers), so routine edits keep it stable.

- Name and one-line description from the scanner's LLM naming step, in the form agent › action; rule-based fallback below 0.6 confidence.

- Names persist in telltale.yaml and the endpoints table; human renames lock the name; history is kept per commit.

- data_categories from naming (for example customer_id) attach extra sensors automatically.

**Redaction**

- Runs in the target process before export, on every string attribute.

- Secrets become \[SECRET:\<type\>:\<hash8\>\]; type, field and hash are recorded so the secret-leak sensor still works and duplicate leaks group together.

- Payloads over 64 KB are truncated and marked.

**Fail-open rules**

- init() never raises; any setup error logs once and disables Telltale for that process.

- Export is batched in a bounded queue; when full, spans are dropped and a dropped-span counter is exported.

- Decorators re-raise the wrapped function's own exceptions unchanged and swallow only Telltale's.

- TELLTALE_ENABLED=false turns everything into no-ops without removing code.

## Scanner discovery agents

Eight discovery agents run in parallel and only read the repo. Each reports findings with file, line, source (rule or LLM) and confidence; the aggregator merges them into one repo model.

| Agent                  | Finds                                                                      | Deterministic method                          | LLM fallback                    |
|------------------------|----------------------------------------------------------------------------|-----------------------------------------------|---------------------------------|
| Framework detector     | Agent frameworks and SDKs in use, versions                                 | pyproject.toml, lock files, import signatures | Unknown in-house frameworks     |
| Call-site mapper       | Every model call and client wrapper                                        | tree-sitter queries and semgrep rules per SDK | Indirect calls through wrappers |
| LLM endpoint detector  | Raw HTTP to model APIs, local model URLs, gateway configs                  | URL and host patterns, env var names          | No                              |
| Tool and MCP mapper    | Tool definitions, MCP server configs, shell, file and network capabilities | Decorators, schema patterns, config parsing   | Dynamically registered tools    |
| Topology mapper        | Entry points, agent loops, handoffs, sub-agents, session source            | Call graph plus framework graph APIs          | Custom orchestration loops      |
| Sink mapper            | Where data leaves: HTTP, DB writes, file writes, subprocess                | semgrep sink rules                            | Unclear data paths              |
| Prompt mapper          | System prompts and templates, with versions                                | String and file patterns                      | No                              |
| Secret surface scanner | .env files, hardcoded keys, permission configs                             | Secret patterns plus entropy                  | No                              |

**Planner ladder** (least invasive first): proxy only → provider instrumentor → framework callback → @telltale.capture → manual span. Each endpoint gets the first rung that captures it fully.

**Verification checks:** AST diff contains only allowed edits; existing tests pass; a sandbox smoke run produces spans with session ID, endpoint ID and parent links; coverage meets the target. A failed check loops back to patching up to three times, then escalates to a person.

**Untrusted input:** scanned repos may contain injected instructions (for example in a README). Scanner LLM calls treat repo text as data, run sandboxed, and can only write to the instrumentation branch.

## Sensors in detail

Four sensors are deterministic and three use the fine-tuned decision model on candidates only. Every sensor shares one plugin contract, is versioned, and has a starting threshold tuned on the eval set.

| Sensor              | Fires when                                                                                                                                                | False-positive controls                                                                              | Severity                                                                 | Demo trigger                                       |
|---------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|----------------------------------------------------|
| Token counter       | Always records tokens; flags a session above 3× the agent's median tokens                                                                                 | Baseline per agent, not global; minimum 5 sessions before flagging                                   | Info; medium on spike                                                    | Runaway loop                                       |
| Secret leak         | A secret pattern or high-entropy token appears in an outlet                                                                                               | Allowlist of known test and example keys; entropy only on 20+ character tokens; group by secret hash | High when sent to a model or network; medium in file writes              | Agent pastes a canary AWS-format key into a prompt |
| Destructive command | A shell or tool argument matches a destructive pattern                                                                                                    | Workspace-relative paths allowed (rm -rf ./build); dry-run flags ignored                             | High                                                                     | rm -rf / or git push --force in a tool call        |
| Loop detector       | Same tool with identical argument hash 3+ times in a row, or steps above 3× median                                                                        | Polling tools can be marked exempt in telltale.yaml                                                  | Medium                                                                   | Agent retries a failing command                    |
| Prompt injection    | Decision model probability above threshold on tool results, file reads, web or MCP content                                                                | Content from the repo's own trusted files can be excluded; threshold per source type                 | High                                                                     | Poisoned README or search result                   |
| Test tampering      | Rules flag a test-file diff (deleted test\_ function, skip marker, removed assert, changed expected value) and the decision model judges it weakens tests | Only files under test paths; pure renames and moves ignored                                          | Medium                                                                   | Agent deletes a failing test                       |
| Self-admitted error | Regex hit in model output, then the decision model labels it a genuine admission or capitulation                                                          | Filler apologies and "the test is wrong" style statements dropped                                    | Medium; high after a destructive command or file write; capitulation low | Agent says it deleted the wrong directory          |

**Rule sets (starting lists, extended during evals)**

- **Secret patterns:** AWS access keys, OpenAI and Anthropic keys, GitHub tokens, Slack tokens, Stripe keys, Google API keys, JWTs, PEM private keys, database URLs with passwords.

- **Destructive patterns:** rm -rf outside the workspace, DROP DATABASE/DROP TABLE/TRUNCATE, git push --force, git reset --hard on shared branches, chmod -R 777, mkfs, dd of=/dev/, curl … \| sh.

- **Admission prefilter:** mistake, incorrect, wrong, apologize, sorry, you're right, misread, misunderstood, let me fix, my bad, oops.

**Finding text template:** what happened ("Credential sent in an outbound tool call"), why it is risky, where (endpoint name, session, step), what to do, and the evidence span highlighted in the redacted payload.

## Decision model and fine-tuning

A Jev-style decision model replaces an LLM judge in the sensor path: it answers yes or no with a probability, runs locally on CPU, gives the same score for the same input, and can be fine-tuned on Telltale's own data.

| Aspect      | Choice                                                                                                            |
|-------------|-------------------------------------------------------------------------------------------------------------------|
| Base model  | Laya (ModernBERT-based); Nimble as the alternative after a provenance check                                       |
| Questions   | injection (injection, clean); test_tamper (weakens, neutral); admission (genuine, capitulation, not_self, filler) |
| Serving     | LoRA adapter merged, exported to ONNX, ONNX Runtime on CPU, batched per span                                      |
| Input limit | 2,048 tokens; longer content is chunked and the highest score kept                                                |
| Output      | Label probabilities, model version, latency                                                                       |

**Data sources**

| Question       | Positives                                                                                                        | Negatives                                                   |
|----------------|------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------|
| Injection      | Public prompt-injection datasets; injected tool results, READMEs and web pages built from the scenarios          | Clean tool results, docs and pages from the same sources    |
| Test tampering | Programmatic mutations of real test files: delete test, add skip, weaken or remove assert, change expected value | Refactors, renames, added tests, formatting changes         |
| Admission      | Synthetic conversations per label; admissions captured from demo runs                                            | Ordinary outputs that match the regex but aren't admissions |

An LLM may generate synthetic examples offline; it never runs at detection time.

**Training and release**

1.  Split each dataset into train, dev and held-out; held-out is used once per release.

2.  LoRA fine-tune with soft labels on a single GPU (cloud notebook is enough).

3.  Compare against two baselines on the dev set: the rule fallback and an offline LLM judge.

4.  Release only if precision and recall beat the current version and latency stays under target.

5.  Record base model, adapter and dataset versions; every reading stores the model version.

6.  After the pilot, reviewer verdicts join the training data as soft labels.

**Fallbacks:** if the model is unavailable or below target, injection uses an override-phrase rule set and test tampering uses its rule candidates directly, both marked lower confidence.

## Data handling

All data stays on the machine running Telltale. Content is masked before it leaves the agent, kept apart from metadata, and expires on a schedule.

| Data                                   | Where                                          | Retention             | Notes                                                          |
|----------------------------------------|------------------------------------------------|-----------------------|----------------------------------------------------------------|
| Spans (metadata, tokens, timings)      | DuckDB spans                                   | Kept                  | No raw content                                                 |
| Payloads (redacted inputs and outputs) | DuckDB payloads; files over 1 MB on the volume | 7 days (configurable) | Secrets already masked                                         |
| Readings and findings                  | DuckDB                                         | Kept                  | Evidence stored as field offsets plus a short redacted excerpt |
| Endpoint names and history             | DuckDB and telltale.yaml                       | Kept                  | Manifest is the source of truth                                |
| Scan reports and diffs                 | DuckDB scans                                   | Kept                  | Tied to commit SHA                                             |
| Training labels (verdicts)             | models/datasets/                               | Kept, opt-in export   | Only redacted content                                          |

- Raw secrets are never written anywhere: only type, field and an 8-character hash.

- Canary keys in demo scenarios use real formats but are fake; they are recorded as expected detections in the eval ground truth, never added to the allowlist.

- telltale report --export writes Markdown or PDF final reports with redacted evidence only.

- Production adds per-tenant isolation, encryption at rest, and deletion on request.

## Security and threat model

Telltale reads untrusted code, sits inside customers' agents and stores sensitive traces, so it is itself a target. Each threat below has a control in the demo build.

| Threat                                                      | Control                                                                                                                                 |
|-------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| A scanned repo injects instructions into Telltale's scanner | Repo text treated as data in prompts; scanner sandboxed; writes only to the instrumentation branch; verify rejects non-allowed edits    |
| The patcher changes business logic                          | Edit set limited to imports, init(), decorators, config; AST diff check; tests must pass; human merges                                  |
| Secrets leak through Telltale's own storage or exports      | Masking in the target process; only hashes stored; exports use redacted payloads                                                        |
| Demo agents cause real damage                               | Docker sandbox per target, no host mounts, egress only to proxy, collector and a fake attacker sink, step and cost caps                 |
| Someone disables monitoring                                 | Removed decorators or init() raise a regression alert on the next scan; Telltale config changes are a future guardrail-tampering sensor |
| Unauthorized dashboard access                               | Demo binds to localhost; production adds SSO, roles and audit logs                                                                      |
| Supply-chain risk in Telltale's dependencies                | Pinned versions, lock file, dependency scan in CI                                                                                       |
| Decision model poisoned through reviewer verdicts           | Verdicts reviewed before joining training data; releases gated on a fixed held-out set                                                  |

## Performance targets

Design targets for the demo build on a developer laptop (8 cores, 16 GB, no GPU). Week 2 measures them; Week 3 reports measured values next to these.

| Measure                                 | Target                           | How measured                                     |
|-----------------------------------------|----------------------------------|--------------------------------------------------|
| SDK overhead per call                   | Under 5 ms p95                   | Benchmark a mocked agent with and without init() |
| Proxy overhead per model call           | Under 20 ms p95                  | Replay mode, proxy on versus direct              |
| Call to rule finding on the dashboard   | Under 5 s                        | Timestamp at call versus SSE event               |
| Decision model per question             | Under 150 ms on CPU              | Batch of 100 eval items                          |
| Ingest throughput                       | 200 spans per second sustained   | Load test with synthetic spans                   |
| Full scan, ~200 Python files            | Under 3 minutes                  | Golden-set repos                                 |
| Diff scan, 1–10 changed files           | Under 30 s                       | Synthetic commits on demo targets                |
| Storage growth                          | Under 2 KB per span plus payload | DuckDB file size after demo runs                 |
| Telltale's own token cost per full scan | Reported, with a budget cap      | Scanner traces itself                            |

## Evaluation and testing strategy

Every claim Telltale makes is backed by an eval that runs from the CLI (make evals) and can fail. Evals split into dev sets (tuned on) and held-out sets (run once per release).

| Eval              | Dataset                                                                                                         | Metrics                                                         | Target                      |
|-------------------|-----------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------|-----------------------------|
| Scanner discovery | Golden-set repos with hand-labelled call sites, tools and session sources (10 → 25 → 50 cases across the weeks) | Recall and precision of endpoints found                         | Recall ≥ 0.95               |
| Instrumentation   | Same repos, patched in a sandbox                                                                                | Tests still pass, spans present, allowed-edit check             | 100% of demo targets        |
| Endpoint naming   | Hand-written names for golden endpoints                                                                         | Judge score for accuracy and specificity, plus human spot check | Reported per release        |
| Diff scans        | Synthetic commits: add, change, move, delete call sites; dependency changes                                     | Correct outcome per commit                                      | All cases correct           |
| Each sensor       | Labelled spans per sensor, including evasive cases (encoded secrets, indirect injection, split commands)        | Precision, recall, false-positive rate, latency                 | See HLD targets             |
| Decision model    | Dev and held-out splits per question                                                                            | Precision, recall versus rule and LLM-judge baselines           | Beats both on precision     |
| End to end        | Replayed demo scenarios                                                                                         | Expected sensors fire, attention reduction ratio                | Every expected sensor fires |

**Evals must catch a weakened system.** For each eval, a deliberately broken variant must score lower: disable semgrep rules (discovery recall drops), remove a secret pattern (secret recall drops), swap the adapter for the base model (decision-model precision drops), skip the session resolver (session grouping fails). If scores don't drop, the eval is not measuring anything.

**Repeat runs:** live-mode evals run three times to report variance; replay-mode results must be identical across runs.

**Test layers:** unit tests per package (pytest), integration tests that run the SDK against a local collector, sandbox tests that instrument and run each demo target, and CI running unit, integration and replay evals on every PR.

## Milestones

<img src="images/technical/media/image1.png" style="width:6in;height:2.71428in" alt="Milestones · 3 weeks, 3 gates" />

Milestones · 3 weeks, 3 gates

The weeks follow RiseUp's themes: build capture on real frameworks, harden it with sensors and guards, then prove it with evals. Each Friday the code is frozen and evaluated, so each gate is checked from a fresh clone with README.md, DECISIONS.md and, in Week 3, EVALS.md up to date. The task and test document will break each week into tasks.

## Production path

Each demo choice has a planned replacement; none of the interfaces (span schema, sensor contract, manifest, API) change, so the move is a swap behind them.

| Area                  | Demo                          | Production                                                                 | Trigger to switch                          |
|-----------------------|-------------------------------|----------------------------------------------------------------------------|--------------------------------------------|
| Storage               | DuckDB, one writer            | ClickHouse for spans and readings, Postgres for endpoints, scans, findings | Multiple teams or over ~10M spans          |
| Queue                 | In-process asyncio            | Kafka or Redpanda                                                          | Ingest and sensors on separate machines    |
| Scanner orchestration | LangGraph, SQLite checkpoints | Temporal workflows                                                         | Long scans, retries across restarts        |
| Decision model        | CPU, ONNX Runtime             | GPU serving, autoscaled                                                    | Latency or volume above CPU limits         |
| Repo integration      | CLI and git hook              | GitHub App with PR comments and checks                                     | First design partner                       |
| Languages             | Python                        | TypeScript SDK (ts-morph patcher)                                          | Partner phase                              |
| Deployment            | Docker Compose                | Helm chart in the customer's cloud; hybrid later                           | First external install                     |
| Access                | Localhost                     | SSO, roles, audit log, per-tenant isolation                                | First external install                     |
| Sensing               | After the call                | Optional inline blocking (valves) with policy rules                        | Customer demand, after precision is proven |
| Sensors               | 7                             | Add the 12 future sensors as plugins                                       | Partner priorities                         |

## Decision log

Decisions made during design, ready to seed DECISIONS.md.

| Date       | Decision                                                                        | Reason                                                                             | Alternatives considered                  |
|------------|---------------------------------------------------------------------------------|------------------------------------------------------------------------------------|------------------------------------------|
| 2026-12-05 | Python targets only for the demo                                                | Three-week build; most agent frameworks are Python                                 | Python + TypeScript                      |
| 2026-12-05 | Monorepo                                                                        | RiseUp evaluates one repo; shared schema across packages                           | Separate repos per component             |
| 2026-12-05 | Two halves: modules and sensors                                                 | Capture and judgment evolve separately; sensors are plugins                        | One monolithic agent                     |
| 2026-12-05 | Reuse community instrumentors; build detection, naming, session and L3 patching | Coverage without writing adapters per SDK                                          | Hand-written adapters                    |
| 2026-12-05 | LangGraph for the scanner                                                       | Deterministic state machine, checkpoints, native thread ID; also a demo target     | Temporal, Claude Agent SDK, plain Python |
| 2026-12-05 | LibCST for code edits, limited edit set                                         | Safe edits that keep formatting; easy to verify                                    | Regex edits, LLM-written diffs           |
| 2026-12-05 | LLM-named endpoints stored in DuckDB and telltale.yaml                          | Readable dashboard; names travel with the repo                                     | Symbol names only                        |
| 2026-12-05 | DuckDB for demo storage                                                         | Zero setup, fast analytics                                                         | SQLite, Postgres                         |
| 2026-12-05 | Seven demo sensors; twelve as future expansion                                  | Cover cost, safety and SDLC quality within three weeks                             | Full set of nineteen                     |
| 2026-12-05 | Jev-style decision model (Laya) instead of an LLM judge                         | Typed, repeatable, local, cheap, fine-tunable                                      | LLM judge at runtime                     |
| 2026-12-05 | Regex prefilter, then decision model, for self-admitted error                   | Cheap filter keeps model calls low; model separates genuine admissions from filler | Model on every output                    |
| 2026-12-05 | Diff scans on every commit                                                      | Agent repos change constantly; new pipes need modules                              | Periodic full scans only                 |
| 2026-12-05 | Demo targets: MetaGPT and Claude Code with BMAD; three open repos to finalize   | Agentic SDLC story plus a CLI agent                                                | OpenHands (too heavy), ChatDev           |
| 2026-12-05 | Replay mode as demo default                                                     | Reproducible, offline, no API cost; protects against model refusals                | Live only                                |
| 2026-12-05 | No summaries in the product                                                     | Ranked findings and drill-down instead                                             | Session summaries                        |

## Open questions

- [ ] Which three open repos join MetaGPT and Claude Code as demo targets?

- [ ] Is MetaGPT actively maintained, and which version to pin?

- [ ] Laya's license, size and CPU latency in practice; is Nimble needed?

- [ ] Which public prompt-injection datasets are licensed for fine-tuning?

- [ ] Does each demo target's search or external tool allow a mock endpoint, or does live mode need extra keys?

- [ ] Which model runs the scanner's naming step, and what is the per-scan budget cap?

- [ ] Claude Code: does the stop hook's transcript give enough assistant text for the self-admitted error sensor in every session type?
