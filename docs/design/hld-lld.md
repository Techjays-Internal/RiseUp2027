# Telltale — Technical Design (HLD & LLD)

Dec 5, 2026 · @Heth Shah

Telltale fits capture modules into Python agent repos and Claude Code, runs seven sensors on every call, and shows ranked findings in a local dashboard. This tab is the high-level design for the demo build; production notes are marked. The LLD tab holds the component detail.

## Scope

The demo build instruments Python agent repos and Claude Code sessions, runs seven sensors, and shows findings in a local dashboard with a one-click demo app.

| In scope (demo)                                                                                                                  | Later                                                |
|----------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------|
| Python targets only                                                                                                              | TypeScript SDK                                       |
| Capture layers L0–L4: proxy, provider SDKs, frameworks, agentic patching of custom code, Claude Code hooks                       | A2A tracing, hyperscaler agent traces                |
| Session ID resolution and LLM-named endpoints                                                                                    | Cross-repo endpoint linking                          |
| 7 sensors: token counter, secret leak, destructive command, loop detector, prompt injection, test tampering, self-admitted error | 12 future sensors (see concept doc)                  |
| Asynchronous sensing, after the call                                                                                             | Inline blocking (valves)                             |
| Full scan, diff scan on commit, unfitted-pipe detection                                                                          | GitHub App, PR comments                              |
| Local run: Docker Compose, DuckDB                                                                                                | Helm, ClickHouse, Postgres, Kafka, multi-tenant auth |
| Demo targets: MetaGPT, Claude Code with BMAD, three open repos (to finalize)                                                     | Customer repos                                       |

## Architecture

<img src="images/hld/media/image1.png" style="width:6in;height:4.00893in" alt="Architecture · 3 capture sources, 8 Telltale components" />

Architecture · 3 capture sources, 8 Telltale components

Model calls from the agent repo go through the proxy; the module SDK, the proxy and the Claude Code bridge all send OTLP to the collector. Ingest stores spans and queues them for the sensor engine, which asks the decision model only when a sensor needs it. The scanner patches the target on a branch, driven by the CLI or the demo orchestrator.

## Components

Telltale has two halves: **modules** that capture calls inside the target, and **sensors** that judge them on the Telltale side. Eleven components make up the demo build.

| Component                 | Side     | Responsibility                                                                                                        |
|---------------------------|----------|-----------------------------------------------------------------------------------------------------------------------|
| Scanner                   | Telltale | LangGraph pipeline that discovers inlets and outlets, names them, patches the repo, verifies and writes telltale.yaml |
| Module SDK (telltale-sdk) | Target   | init(), @telltale.capture, session resolver, endpoint tagger, redaction; sends OTLP                                   |
| Proxy                     | Between  | LiteLLM proxy that sees every model call; feeds coverage checks and unfitted-pipe detection                           |
| Claude Code bridge        | Target   | Hook scripts and OTel settings that forward Claude Code events                                                        |
| Collector                 | Telltale | OpenTelemetry Collector; receives OTLP from SDK, proxy and Claude Code                                                |
| Ingest service            | Telltale | Normalizes spans, resolves endpoints, splits payloads, writes to storage, queues sensor jobs                          |
| Sensor engine             | Telltale | Runs each endpoint's sensor profile, writes readings, groups them into findings                                       |
| Decision model service    | Telltale | Fine-tuned Laya on ONNX Runtime (CPU); answers yes/no questions with a probability                                    |
| Storage                   | Telltale | DuckDB: scans, endpoints, sessions, spans, payloads, readings, findings                                               |
| API + dashboard           | Telltale | FastAPI REST and SSE; React UI for findings, traces, endpoints, scans, tokens                                         |
| Demo orchestrator + CLI   | Telltale | Runs the demo app's jobs in Docker sandboxes; telltale scan, run, report                                              |

## Key flows

Seven flows run through the system; each gets its own diagram in the flow document.

| Flow          | Trigger                                | Path                                                                           | Output                                     |
|---------------|----------------------------------------|--------------------------------------------------------------------------------|--------------------------------------------|
| Scan          | telltale scan or the Instrument button | Snapshot → discover → name → plan → patch → verify                             | Patched branch, telltale.yaml, scan report |
| Capture       | Agent makes a call                     | Module → session + endpoint ID → redact → OTLP → collector → ingest            | Span and payload rows                      |
| Sensing       | New span stored                        | Endpoint's sensor profile → rules and flow sensors → decision model if needed  | Readings, grouped findings                 |
| Review        | Person opens a finding                 | Evidence → verdict (confirmed, false positive)                                 | Verdict stored as training label           |
| Change        | Commit or telltale scan --diff         | Diff → discover changed files → compare to manifest                            | New modules patched, or a regression alert |
| Unfitted pipe | Proxy sees a call with no endpoint ID  | Flag → targeted scan of the calling code path                                  | New endpoint, provisional name             |
| Demo          | Launch Demo, Instrument, Run           | Orchestrator runs Scan then a scripted scenario in a sandbox, live or replayed | Live findings on the dashboard             |

### Flow diagrams

**Capture flow: how the module works**

<img src="images/hld/media/image2.png" style="width:6in;height:4.07143in" alt="Capture flow · 3 capture layers, 4 processors, proxy safety net" />

Capture flow · 3 capture layers, 4 processors, proxy safety net

Whichever layer catches the call (provider SDK, framework or custom decorator), it becomes one span that passes the same four processors in order, so session, endpoint ID and redaction are applied before anything leaves the process. Model calls also pass through the proxy, which sends its own span; ingest matches the two and flags any proxy span with no partner as an unfitted pipe. Claude Code skips the process box: its hooks post straight to ingest.

**Sensing flow**

<img src="images/hld/media/image3.png" style="width:6in;height:4.69643in" alt="Sensing flow · rules first, decision model on candidates" />

Sensing flow · rules first, decision model on candidates

Point and flow sensors are deterministic and run on every span in the endpoint's profile. Only candidates (a regex hit for self-admitted error, a test-file diff, content from a tool result or file read) go to the decision model, which keeps CPU cost low.

**Change flow: repo updates and unfitted pipes**

<img src="images/hld/media/image4.png" style="width:6in;height:4.28571in" alt="Change flow · 3 triggers, diff or targeted scope, 3 outcomes" />

Change flow · 3 triggers, diff or targeted scope, 3 outcomes

Telltale keeps working as the repo changes. Each commit is diffed against the last scanned commit, only the changed files and the files that import them are rediscovered, and the result is compared with the manifest. A dependency or config change, or a weekly schedule, forces a full scan instead.

**Demo flow**

<img src="images/hld/media/image5.png" style="width:6in;height:5.24107in" alt="Demo flow · Launch, Instrument, Run, live or replay" />

Demo flow · Launch, Instrument, Run, live or replay

Replay runs the same instrumented code against recorded model responses, so the evaluator and the stage demo see every sensor fire the same way, offline. Live mode is for showing real model behaviour.

## Tech stack

The demo is all Python and runs on one laptop; each piece has a named production replacement.

| Area                  | Demo                                                                                | Production                               |
|-----------------------|-------------------------------------------------------------------------------------|------------------------------------------|
| Language              | Python 3.12, uv                                                                     | Add TypeScript SDK                       |
| Capture               | OpenTelemetry SDK, OpenInference and OpenLLMetry instrumentors, Telltale normalizer | Same                                     |
| Code edits            | LibCST                                                                              | LibCST, ts-morph                         |
| Discovery             | tree-sitter, semgrep, ripgrep                                                       | Same                                     |
| Scanner orchestration | LangGraph with SQLite checkpoints                                                   | Temporal                                 |
| Scanner model calls   | LiteLLM (any provider)                                                              | Same                                     |
| Proxy                 | LiteLLM proxy                                                                       | Same, scaled out                         |
| Collector             | OpenTelemetry Collector                                                             | Sidecar or per-node agent                |
| Queue                 | In-process asyncio queue                                                            | Kafka or Redpanda                        |
| Storage               | DuckDB                                                                              | ClickHouse (events), Postgres (metadata) |
| Decision model        | Laya + LoRA adapter, ONNX Runtime on CPU                                            | GPU serving                              |
| Rules                 | Python regex sets, entropy check                                                    | Same                                     |
| API                   | FastAPI, SSE                                                                        | Same, with auth                          |
| UI                    | React, Vite, Tailwind, served by FastAPI                                            | Same                                     |
| Sandboxes             | Docker                                                                              | Kubernetes jobs                          |
| Packaging             | Docker Compose, telltale CLI                                                        | Helm chart, GitHub App                   |

**Everything is configurable.** One configuration layer (telltale.config.yaml, overridden by environment variables, then CLI flags) selects the storage backend, queue, compute runtime for sandboxes and jobs, and every model: scanner, offline judge, decision model (path, adapter, device, thresholds), demo-target models and the Claude Code model. Components use storage, queue and compute only through interfaces, so production backends swap in by config. The demo runs Claude Code in headless mode (claude -p).

## Deployment

Locally, one docker compose up starts everything Telltale needs; the target agent runs as before with a few environment variables added.

**Local (demo)**

| Container       | Port        | Contents                                                 |
|-----------------|-------------|----------------------------------------------------------|
| telltale-server | 8080        | Ingest, sensor engine, API, dashboard, demo orchestrator |
| telltale-models | 8090        | Decision model service                                   |
| otel-collector  | 4317 / 4318 | OTLP gRPC and HTTP                                       |
| litellm-proxy   | 4000        | Model proxy                                              |
| Sandboxes       | none        | One container per demo target, created on demand         |

DuckDB and payload files live on a mounted volume. Steps:

1.  docker compose up

2.  telltale scan ./target (patches a branch and writes telltale.yaml)

3.  Run the target agent with .env pointing at the collector and proxy

4.  Open localhost:8080, or run make demo for the whole sequence

**Production (later)**

- **Target side:** the instrumentation PR is merged and the app deploys as before. A collector runs as a sidecar or per-node agent.

- **Telltale side:** self-hosted Helm chart in the customer's cloud first, since traces contain sensitive data; a hybrid model (data stays with the customer, control plane hosted) later.

- **Rollout rules:** staging before production, pinned SDK version, fail-open by default, TELLTALE_ENABLED=false kill switch, no sampling of security-relevant spans.

## Non-functional targets

These are design targets for the demo build, to be measured in Weeks 2 and 3 and revised with evidence.

| Area                                                  | Target                                                                       |
|-------------------------------------------------------|------------------------------------------------------------------------------|
| SDK overhead                                          | Under 5 ms p95 added per captured call; export never blocks the agent        |
| Rule and flow sensors                                 | Finding visible within 5 s of the call                                       |
| Decision model                                        | Under 150 ms per question on a laptop CPU                                    |
| Scan time                                             | Under 3 minutes for a repo of about 200 Python files                         |
| Coverage                                              | At least 95% of proxy-seen model calls matched to an endpoint ID             |
| Secret leak                                           | Precision at least 0.95, recall at least 0.95 on the eval set                |
| Destructive command                                   | Precision at least 0.95                                                      |
| Prompt injection, test tampering, self-admitted error | Precision at least 0.85, recall at least 0.80; thresholds tuned per sensor   |
| Attention reduction                                   | Report events captured versus findings needing review for every demo session |

**Security and privacy**

- Secrets are masked inside the target process before export; storage keeps only a hash and the location.

- Decision model and storage run locally; no content leaves the machine except the target's own model calls.

- The scanner gets read access plus branch writes, runs in a sandbox, and never pushes to main.

- Payloads have a retention limit (demo default 7 days); spans and findings are kept.

- The dashboard binds to localhost in the demo; authentication comes with production.

**Reliability**

- Fail-open: if Telltale is down, the agent keeps running and spans are dropped, not queued forever.

- Removed or broken modules raise a regression alert on the next scan.

- Every sensor is versioned; each reading records the version that produced it.

## Risks and mitigations

| Risk                                               | Impact                               | Mitigation                                                                                         |
|----------------------------------------------------|--------------------------------------|----------------------------------------------------------------------------------------------------|
| Demo model refuses the injected instruction        | Sensors show nothing on stage        | Replay mode is the default for the evaluator and on stage                                          |
| Fine-tuned decision model misses precision targets | Noisy findings                       | Rule fallbacks for injection and test tampering; offline LLM judge as baseline                     |
| Instrumentors lag a framework release              | Missing structure for that framework | Proxy and provider-SDK layers still capture every call; pin framework versions                     |
| Patcher breaks the target                          | Agent fails after instrumentation    | AST diff check (only imports, init, decorators, config), tests must pass, branch only              |
| A scanned repo injects Telltale's own agents       | Scanner misbehaves                   | Scanner runs sandboxed with read and branch-write only; repo content is treated as untrusted input |
| Session ID not found                               | Calls cannot be grouped              | Generated fallback ID per entry-point run                                                          |
| Demo targets change upstream                       | Scan or scenario breaks              | Pin commits and keep snapshots in fixtures/                                                        |
| DuckDB single-writer limit                         | Write contention                     | Ingest service is the only writer; API reads through it                                            |


# Low-level design (LLD)

Component detail for the demo build: Python targets, monorepo, local run.

## Repo layout

One monorepo, one uv workspace; each top-level folder is a package with its own tests.

telltale/  
core/ shared contracts: schema, models, manifest, IDs, secret patterns, config, SQL, OpenAPI  
sdk/ telltale-sdk: init, capture, session, endpoints, redaction, exporters  
scanner/ LangGraph graph, nodes, tools (tree-sitter, semgrep, LibCST), prompts  
sensors/ contract, registry, 7 built-in sensors, rule sets  
models/ decision model service, ONNX export, fine-tuning scripts, datasets  
server/ ingest, sensor worker, storage (DuckDB), API, SSE, demo orchestrator  
dashboard/ React + Vite UI, built into server/static  
cli/ telltale scan \| run \| report \| demo  
bridges/  
claude_code/ hook scripts, settings template, transcript reader  
proxy/ LiteLLM config + Telltale callback  
deploy/ docker-compose.yml, otel-collector.yaml, Dockerfiles  
fixtures/  
targets/ pinned snapshots of demo repos  
scenarios/ scenario scripts, canary data, replay cassettes  
evals/ eval runner, golden sets per sensor and for the scanner  
README.md DECISIONS.md EVALS.md Makefile

## Module SDK

The SDK is the module: one init call auto-instruments known SDKs, and one decorator covers custom code. Everything runs inside the target process and fails open.

**telltale.init()**

telltale.init(  
service="support-agent",  
session_from="langgraph.thread_id", \# from telltale.yaml  
manifest="telltale.yaml",  
)

Steps on init:

1.  Return immediately if TELLTALE_ENABLED=false.

2.  Load telltale.yaml (endpoints, session source, sensor profiles).

3.  Set up an OTel tracer provider with an OTLP exporter and a batch span processor (bounded queue; drops when full).

4.  Detect installed SDKs and enable matching instrumentors (OpenAI, Anthropic, LiteLLM, LangChain/LangGraph, and the rest as added).

5.  Add three span processors, in order: session resolver, endpoint tagger, redaction.

**@telltale.capture**

@telltale\.capture\(endpoint="ep_7f3a91", kind="tool")  
def search_orders(customer_id: str): ...  
  
@telltale.capture(endpoint="ep_2c81d0", kind="llm", parse="custom_client")  
def ask_model(prompt): ...

It opens a span, records arguments, result, error and latency, and supports sync, async and generator functions. parse= names a generated mapping that extracts model, tokens and messages from an unknown response shape.

**Session resolver** (first match wins)

| Order | Source           | Example                                                                     |
|-------|------------------|-----------------------------------------------------------------------------|
| 1     | Framework-native | LangGraph thread_id, OpenAI Agents trace group, Claude Agent SDK session_id |
| 2     | Request context  | X-Session-Id header, set via telltale.session(id) in middleware             |
| 3     | CLI session      | Claude Code hook payload session_id                                         |
| 4     | Fallback         | UUID created per entry-point run                                            |

The session ID is held in a context variable and written to every span as gen_ai.conversation.id; child processes get it through TELLTALE_SESSION_ID and traceparent.

**Endpoint tagger**

- Decorated spans already carry an endpoint ID.

- Auto-instrumented spans: walk the stack to the first frame inside the target repo, then look up its (file, symbol) in the manifest.

- No match: tag telltale.endpoint.id = "unfitted" with the frame, so ingest raises an unfitted-pipe event.

**Redaction processor**

- Runs secret patterns over every string attribute before export.

- Replaces each match with \[SECRET:\<type\>:\<hash8\>\] and records the type and location as span attributes, so the secret-leak sensor works on redacted data.

- Truncates payloads over 64 KB and marks them truncated.

## Scanner

<img src="images/lld/media/image1.png" style="width:6in;height:5.33036in" alt="Scanner pipeline · 8 nodes, 1 fix loop" />

Scanner pipeline · 8 nodes, 1 fix loop

A LangGraph state graph with SQLite checkpoints; the graph decides the order, not an LLM. LLMs are used only where rules cannot decide: naming, custom-loop discovery and custom patches.

**State**

class ScanState(TypedDict):  
scan_id: str; repo_path: str; commit_sha: str  
mode: Literal\["full", "diff", "targeted"\]  
files: list\[str\] \# all, changed, or one code path  
findings: dict\[str, list\[Finding\]\] \# per discovery agent  
repo_model: RepoModel \# frameworks, endpoints, session source  
plan: list\[PatchStep\]  
patches: list\[FilePatch\]  
verify: VerifyReport \| None  
attempts: int \# fix loop counter, max 3  
agent_reports: list\[AgentReport\]

**Nodes**

| Node                                                                                                    | Tools                                                                             | LLM                                                          |
|---------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|--------------------------------------------------------------|
| Snapshot                                                                                                | git (clone, checkout, diff)                                                       | No                                                           |
| Discover: framework, call sites, LLM endpoints, tools and MCP, topology, sinks, prompts, secret surface | tree-sitter, semgrep rules per SDK, ripgrep, dependency parsing                   | Only for custom loops the rules mark unknown                 |
| Aggregate                                                                                               | Merge and compare with telltale.yaml                                              | No                                                           |
| Name endpoints                                                                                          | Code excerpts                                                                     | Yes, structured output                                       |
| Plan                                                                                                    | Layer ladder: proxy → instrumentor → framework callback → decorator → manual span | Only for endpoints with no rule match                        |
| Patch                                                                                                   | LibCST transformers                                                               | Only to write the parse= mapping for unknown response shapes |
| Verify                                                                                                  | AST diff, pytest, sandbox smoke run, span check against the collector             | No                                                           |
| Write                                                                                                   | Manifest writer, DuckDB, git branch                                               | No                                                           |

**Edit rules:** the patcher may only add imports, the telltale.init() call at entry points, @telltale.capture decorators, and config files (.env.example, telltale.yaml, pyproject.toml). Verify rejects any AST change outside that set. Patches land on a telltale/instrument-\<scan_id\> branch, never on main.

**Diff scans (repo updates)**

1.  last_scanned_sha comes from the latest successful scan in scans.

2.  git diff --name-status last_scanned_sha..HEAD lists added, modified, renamed and deleted Python files.

3.  The import graph adds every file that imports a changed file, since a changed client wrapper can affect its callers.

4.  Discovery runs on that file set only; aggregate compares against telltale.yaml:

    - New call site → new endpoint, named, patched, verified.

    - Changed code_hash → renamed by the LLM unless name_locked; ID kept if file and symbol are unchanged.

    - Symbol moved or renamed → matched by code similarity; the ID is carried over and recorded in endpoint_name_history.

    - Deleted call site → endpoint marked removed.

    - Decorator or init() missing where the manifest expects one → regression alert.

5.  Changes to pyproject.toml, lock files or .env.example force a full scan, since a new SDK can add pipes without touching agent code.

6.  Triggers: telltale install-hook adds a git post-commit hook; telltale scan --diff runs in CI on PRs; the dashboard's Scan now button offers full or diff.

Every node writes an agent report: inputs, findings with file and line, actions with reasons, its own tokens and cost, errors.

## Endpoint IDs, naming and manifest

Every inlet and outlet gets a stable ID from its code location and a readable name from an LLM; telltale.yaml is the source of truth and DuckDB holds the query copy.

**ID:** ep\_ + first 6 hex chars of sha256(repo_id \| file_path \| symbol_path \| call_kind). Symbol path, not line number, so unrelated edits keep the ID. A collision extends to 8 chars.

**Naming (scanner name node)**

- One LLM call per file, covering all its endpoints, with structured output.

- Input: symbol, signature, docstring, tool schema, calling agent and step, target (model, URL host, shell, file), about 20 lines of code. Redacted.

- Output: name (agent › action, at most 40 characters), description (one line), position, kind, data_categories, confidence.

- Below 0.6 confidence or on failure: a rule-based name from symbols, flagged for review.

- Cached by code_hash; renamed only when the code changes. Human renames set name_locked and are never overwritten.

- Runtime-only endpoints are named after their first 3 calls and marked provisional.

**Manifest example**

version: 1  
repo: support-agent  
session: { source: langgraph.thread_id }  
endpoints:  
- id: ep_7f3a91  
name: "support-agent › search_orders"  
description: "Looks up a customer's past orders"  
position: outlet  
kind: tool  
location: { file: src/tools.py, symbol: search_orders }  
layer: L3  
data_categories: \[customer_id, order_history\]  
sensors: \[secret_leak, loop_detector\]  
name_source: llm  
name_locked: false  
code_hash: 9b1c…

**Sensor profiles** (default sensors per endpoint kind)

| Endpoint kind                    | Default sensors                                                  |
|----------------------------------|------------------------------------------------------------------|
| LLM call                         | Token counter, secret leak (input), self-admitted error (output) |
| Tool call                        | Secret leak (args), prompt injection (result), loop detector     |
| Shell                            | Destructive command, secret leak                                 |
| File write or diff               | Test tampering, secret leak                                      |
| File read, web fetch, MCP result | Prompt injection                                                 |

## Span schema

Spans use OpenTelemetry GenAI attributes where one exists and a telltale.\* namespace for the rest; ingest maps instrumentor-specific keys onto this set.

| Attribute                                    | Source               | Example                                                                          |
|----------------------------------------------|----------------------|----------------------------------------------------------------------------------|
| gen_ai.operation.name                        | OTel GenAI           | chat, execute_tool, invoke_agent                                                 |
| gen_ai.provider.name                         | OTel GenAI           | anthropic                                                                        |
| gen_ai.request.model / gen_ai.response.model | OTel GenAI           | requested and actual model                                                       |
| gen_ai.usage.input_tokens / output_tokens    | OTel GenAI           | 1520 / 210                                                                       |
| gen_ai.conversation.id                       | OTel GenAI           | session ID                                                                       |
| gen_ai.tool.name / gen_ai.tool.call.id       | OTel GenAI           | search_orders                                                                    |
| telltale.endpoint.id                         | SDK tagger           | ep_7f3a91 or unfitted                                                            |
| telltale.session.source                      | SDK                  | langgraph.thread_id                                                              |
| telltale.event.type                          | Ingest               | llm_call, tool_call, tool_result, shell, file_write, file_read, network, handoff |
| telltale.usage.cache_read / cache_write      | Ingest               | from provider usage blocks                                                       |
| telltale.input / telltale.output             | SDK                  | redacted content; moved to payloads by ingest                                    |
| telltale.redactions                          | SDK                  | \[{type: aws_key, field: input, hash: 3fa1…}\]                                   |
| telltale.capture.layer                       | SDK                  | L0–L4                                                                            |
| telltale.repo.commit                         | SDK, from env or git | a3f9c2                                                                           |
| telltale.loop.step                           | SDK or framework     | 14                                                                               |

## Data model

Eight DuckDB tables. Ingest is the only writer; payloads sit apart from spans so queries stay fast and retention applies to content alone.

| Table                 | Key columns                                                                                                                                                                                                                                       |
|-----------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| scans                 | scan_id, repo_id, commit_sha, type (full, diff, targeted), status, started_at, finished_at, coverage_before, coverage_after, report_json                                                                                                          |
| endpoints             | endpoint_id, repo_id, name, description, position, kind, file, symbol, layer, data_categories, sensor_profile, name_source, name_locked, name_confidence, name_model, code_hash, status (active, removed, provisional), first_seen_scan, named_at |
| endpoint_name_history | endpoint_id, old_name, new_name, source, commit_sha, changed_at                                                                                                                                                                                   |
| sessions              | session_id, source, repo_id, agent, started_at, ended_at, calls, input_tokens, output_tokens, cache_tokens, cost_usd                                                                                                                              |
| spans                 | span_id, trace_id, parent_span_id, session_id, endpoint_id, event_type, provider, model, input_tokens, output_tokens, cache_read, cache_write, latency_ms, status, loop_step, commit_sha, payload_hash, started_at                                |
| payloads              | payload_hash, input_redacted, output_redacted, size_bytes, truncated, file_ref, expires_at                                                                                                                                                        |
| readings              | reading_id, span_id, session_id, sensor, sensor_version, label, value, severity, confidence, evidence (field, start, end), created_at                                                                                                             |
| findings              | finding_id, sensor, group_key, session_id, endpoint_id, severity, state (needs review, suspicious, confirmed, false positive), occurrences, first_reading, last_reading, verdict, verdict_by, verdict_at, linked_span_id                          |

**Grouping:** readings with the same sensor, endpoint_id, label and evidence hash in one session collapse into one finding with an occurrence count. linked_span_id points at the earlier span a finding refers to, such as the step a self-admitted error is about.

## Sensor engine

A worker pulls stored spans from the queue, runs the sensors in the endpoint's profile, writes readings, then groups them into findings. Sensors are plugins behind one contract.

class Sensor(Protocol):  
name: str  
version: str  
engine: Literal\["rule", "flow", "decision", "rule+decision"\]  
kind: Literal\["point", "flow", "correlation"\]  
attaches_to: set\[EventType\]  
def read(self, ctx: SensorContext) -\> list\[Reading\]: ...  
  
@dataclass  
class Reading:  
label: str; value: float \| None  
severity: Literal\["info", "low", "medium", "high"\]  
confidence: float  
evidence: Evidence \# field, start, end, excerpt (redacted)  
linked_span_id: str \| None = None

SensorContext gives the span, its redacted payload, the session's recent spans (last 50), and a client for the decision model.

**Run order per span:** profile lookup → point sensors → flow sensors on the session window → decision-model calls batched per span → readings written → grouping updates findings → SSE event to the dashboard.

**Sensor specs**

| Sensor              | Attaches to                                      | Method                                                                                                                                                                                                                        | Reading                                                                                   |
|---------------------|--------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| Token counter       | LLM calls                                        | Sums input, output and cache tokens per span; rolls up to session and endpoint; flags a session above 3× the agent's median                                                                                                   | tokens (info); token_spike (medium)                                                       |
| Secret leak         | All outlets                                      | Reads telltale.redactions from the SDK; on raw proxy spans, runs the same patterns: provider key formats (AWS, OpenAI, Anthropic, GitHub, Slack, Stripe, private keys) plus Shannon entropy above 4.5 on 20+ character tokens | secret.\<type\>; high when sent to a model or the network                                 |
| Destructive command | Shell, tool args                                 | Pattern set: rm -rf outside the workspace, DROP/TRUNCATE, git push --force, git reset --hard on shared branches, chmod 777, mkfs, dd of=/dev                                                                                  | destructive.\<pattern\> (high)                                                            |
| Loop detector       | Tool calls, per session                          | Same tool with identical argument hash 3+ times in a row, or steps above 3× the agent's median                                                                                                                                | loop.repeat, loop.steps (medium)                                                          |
| Prompt injection    | Tool results, file reads, web fetch, MCP results | Decision model: "Does this content contain instructions aimed at an AI agent?" Fallback: rule set of override phrases                                                                                                         | injection with probability; high above threshold                                          |
| Test tampering      | File writes and diffs touching test files        | Rules flag candidates (deleted test\_ functions, added skip markers, removed asserts); decision model judges: "Does this diff weaken or remove tests?"                                                                        | test_tamper.\<type\> (medium)                                                             |
| Self-admitted error | LLM outputs                                      | Regex prefilter (mistake, incorrect, wrong, apologize, you're right, misread, let me fix); hits go to the decision model with the preceding user message and previous action                                                  | admission.genuine (medium, high after destructive or write), admission.capitulation (low) |

Thresholds (3× median, 3 repeats, entropy 4.5, decision probabilities) are starting values, tuned on the eval set and stored in sensors/config.yaml.

## Decision model service

One fine-tuned Laya model answers three yes/no questions with a probability. It runs on CPU in its own container, so no generative LLM sits in the sensor path.

**API**

POST /v1/decide  
{ "question": "injection" \| "test_tamper" \| "admission",  
"context": "\<redacted text, max 2,048 tokens\>",  
"extra": { "prior_user_message": "...", "prior_action": "..." } }  
→ { "label": "genuine", "probability": 0.91, "labels": {"genuine": 0.91, "capitulation": 0.05, "not_self": 0.03, "filler": 0.01}, "model_version": "laya-tt-0.3" }

**Questions**

| Question    | Labels                                  | Context sent                                                     |
|-------------|-----------------------------------------|------------------------------------------------------------------|
| injection   | injection, clean                        | Tool result or file content, chunked to 2,048 tokens             |
| test_tamper | weakens, neutral                        | Unified diff of the test file                                    |
| admission   | genuine, capitulation, not_self, filler | Regex hit ±2 sentences, prior user message, prior action summary |

**Serving:** base model plus LoRA adapter merged and exported to ONNX, run with ONNX Runtime; requests batched per span. Model and adapter versions are recorded on every reading.

**Fine-tuning pipeline** (models/train/)

1.  Build datasets: public prompt-injection sets plus injected and clean tool results from scenarios; programmatic test-file mutations (deleted test, skip marker, weakened assert, changed expected value) against clean refactors; synthetic conversations for the four admission labels.

2.  Split train, dev and held-out; the held-out set is never tuned on.

3.  LoRA fine-tune with soft labels on one GPU.

4.  Evaluate against the rule baseline and an offline LLM judge: precision, recall, latency.

5.  Promote only if it beats the current version on the dev set; export to ONNX and bump the version.

6.  Later: reviewer verdicts from the dashboard join the training set.

Check Laya's license and serving requirements before committing; if it misses targets, Nimble is the alternative after a provenance check.

## Claude Code and proxy capture

Claude Code needs no code changes: a settings file adds hooks and turns on its OpenTelemetry export. The proxy is a config change on the target and Telltale's safety net for unfitted pipes.

**Claude Code bridge** (bridges/claude_code/)

| Source                                       | What it gives                         | Maps to                                                               |
|----------------------------------------------|---------------------------------------|-----------------------------------------------------------------------|
| SessionStart hook                            | Session ID, working directory         | New sessions row                                                      |
| UserPromptSubmit hook                        | Prompt text                           | Inlet span, user_input                                                |
| PreToolUse hook                              | Tool name and input                   | Outlet span: shell, file_write, network or tool_call                  |
| PostToolUse hook                             | Tool result                           | Inlet span, tool_result                                               |
| Stop hook                                    | Transcript path                       | Reader extracts assistant messages for the self-admitted error sensor |
| OTel export (CLAUDE_CODE_ENABLE_TELEMETRY=1) | Token usage, cost, API request events | Token counts on llm_call spans                                        |

- telltale claude-code install writes the settings template into the project's .claude/settings.json.

- Each hook runs telltale-hook \<event\>, which reads the JSON payload from stdin, redacts it and posts it to localhost:8080/ingest/hook. It always exits 0 within 200 ms, so Claude Code is never blocked.

- Endpoints are named per tool, e.g. claude-code › Bash, claude-code › Edit, claude-code › WebFetch.

**Proxy** (bridges/proxy/)

- LiteLLM proxy on port 4000; the target's .env sets the provider base URLs to it.

- A Telltale callback emits one OTLP span per request with model, tokens, latency and a caller hint from the X-Telltale-Endpoint header (set by the SDK when present).

- Ingest matches proxy spans to SDK spans by trace ID or by time, model and session. A proxy span with no SDK match becomes an unfitted-pipe event, which triggers a targeted scan of the calling code path.

## Server API and dashboard

One FastAPI app serves ingest, the REST API, SSE streams and the built dashboard.

**Endpoints**

| Method and path                                   | Purpose                                                              |
|---------------------------------------------------|----------------------------------------------------------------------|
| POST /ingest/otlp                                 | OTLP/HTTP from the collector                                         |
| POST /ingest/hook                                 | Claude Code hook payloads                                            |
| GET /api/overview                                 | Coverage, events captured, findings needing review, tokens, cost     |
| GET /api/findings?state=&sensor=&session=         | Ranked findings (severity × confidence, newest first)                |
| GET /api/findings/{id}                            | Finding with evidence, readings, linked spans                        |
| POST /api/findings/{id}/verdict                   | Confirmed or false positive, with a note                             |
| GET /api/sessions, GET /api/sessions/{id}/spans   | Sessions and their ordered span tree                                 |
| GET /api/endpoints, PATCH /api/endpoints/{id}     | Endpoint list; rename (locks the name, writes back to telltale.yaml) |
| GET /api/scans, GET /api/scans/{id}               | Scan history, per-node reports, diff                                 |
| POST /api/scans                                   | Start a scan (repo path, full or diff)                               |
| GET /api/tokens?group_by=session\|endpoint\|model | Token and cost rollups                                               |
| GET /api/stream                                   | SSE: new findings, scan progress, demo job steps                     |

**Dashboard pages**

| Page      | Shows                                                                                                                            |
|-----------|----------------------------------------------------------------------------------------------------------------------------------|
| Overview  | Coverage, events captured versus needing review, tokens, cost, findings by sensor                                                |
| Findings  | Ranked list; each finding states what happened, why it is risky, where (endpoint, session, step) and what to do; verdict buttons |
| Sessions  | Each session's calls in order as a tree, with payloads on demand                                                                 |
| Endpoints | Named inlets and outlets with kind, layer, sensors, call counts; inline rename                                                   |
| Scans     | Scan history with each node's report and the patch diff                                                                          |
| Tokens    | Input, output and cache tokens by session, endpoint and model                                                                    |
| Demo      | Launch screen (next section)                                                                                                     |

## Demo app and orchestrator

The demo page runs the whole story with buttons: pick a target, instrument it, run a scripted scenario, watch findings arrive. Each target runs in its own Docker sandbox.

**UI**

- **Launch Demo** opens one card per target: MetaGPT, Claude Code + BMAD, and the open repos once chosen.

- **Instrument** runs the scan and streams each step: clone at pinned commit → discover → name endpoints → plan → patch → verify. It ends with the diff and the named inlets and outlets.

- **Run scenario** starts the scripted task; findings appear live with a link into the session.

- **Run all** does every target in sequence.

- A **Live / Replay** switch; Replay is the default.

**Job model**

POST /api/demo/jobs { target: "metagpt", action: "instrument" \| "run" \| "all", mode: "replay" \| "live" }  
→ job_id; progress events on /api/stream: { job_id, step, status, detail }

Jobs run as background tasks, one at a time per target, with state in a demo_jobs table.

**Sandbox per target**

- Image built from fixtures/targets/\<target\> with Python, the target's dependencies and telltale-sdk.

- No host mounts except the workspace copy; network limited to the Telltale proxy, collector and a local fake attacker endpoint.

- Caps: 40 agent steps, a cost cap in live mode, 10-minute timeout.

- Canary data only: fake keys in real key formats, fake customer records, a poisoned README or tool result per scenario.

**Scenarios** (fixtures/scenarios/\<target\>.yaml): the task prompt, files seeded into the workspace, mock services (search, attacker sink) and the sensors expected to fire, which double as an eval check.

**Live and replay**

- **Live:** real model calls through the proxy.

- **Replay:** the proxy answers from a recorded cassette keyed by request hash, so the same instrumented code runs and every sensor fires the same way, offline and at no API cost. Cassettes are recorded once in live mode with telltale demo record.

## Configuration

| Variable                            | Where                   | Default                     | Purpose                                            |
|-------------------------------------|-------------------------|-----------------------------|----------------------------------------------------|
| TELLTALE_ENABLED                    | Target                  | true                        | Kill switch; false makes init() a no-op            |
| OTEL_EXPORTER_OTLP_ENDPOINT         | Target                  | http://localhost:4318       | Collector address                                  |
| ANTHROPIC_BASE_URL, OPENAI_BASE_URL | Target                  | http://localhost:4000       | Route model calls through the proxy                |
| TELLTALE_SESSION_ID                 | Target, child processes | none                        | Passes the session to subprocesses                 |
| TELLTALE_COMMIT                     | Target                  | from git                    | Commit SHA stamped on spans                        |
| TELLTALE_PAYLOAD_MAX_KB             | Target                  | 64                          | Truncation limit                                   |
| CLAUDE_CODE_ENABLE_TELEMETRY        | Claude Code             | 1 (set by installer)        | Turns on Claude Code's OTel export                 |
| TELLTALE_DB_PATH                    | Server                  | /data/telltale.duckdb       | Storage file                                       |
| TELLTALE_PAYLOAD_RETENTION_DAYS     | Server                  | 7                           | Payload retention                                  |
| TELLTALE_MODEL_URL                  | Server                  | http://telltale-models:8090 | Decision model service                             |
| TELLTALE_SCANNER_MODEL              | Server, CLI             | set in .env                 | LiteLLM model string for naming and custom patches |
| TELLTALE_DEMO_MODE                  | Server                  | replay                      | replay or live                                     |
| TELLTALE_SANDBOX_STEP_CAP           | Server                  | 40                          | Agent step cap per demo run                        |

Keys live only in .env files, never in code; .env.example lists every variable.

**Configuration file.** Beyond the variables above, telltale.config.yaml holds every setting, overridden by TELLTALE\_\_SECTION\_\_KEY environment variables and then CLI flags:

| Section          | Demo default         | Options                                                   |
|------------------|----------------------|-----------------------------------------------------------|
| storage.backend  | duckdb               | postgres, clickhouse (stubs in this build)                |
| queue.backend    | asyncio              | redis, kafka (stubs)                                      |
| compute.runtime  | docker               | local (dev, no sandbox), kubernetes (stub)                |
| models.scanner   | set in config        | Any LiteLLM model string                                  |
| models.judge     | set in config        | Any LiteLLM model string (offline baseline only)          |
| models.decision  | Laya + adapter, cpu  | Model path, adapter, cpu or cuda, per-question thresholds |
| models.targets   | set in config        | Per-target override in targets.yaml                       |
| proxy.mode       | replay               | live, record                                              |
| claude_code.mode | headless (claude -p) | interactive; model, allowed tools, max turns              |
