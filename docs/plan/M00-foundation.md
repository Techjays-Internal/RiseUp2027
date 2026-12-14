# M00 — Foundation and shared contracts

- **Purpose:** Create the monorepo, tooling, shared contracts and fixtures that let every other module be built in parallel without waiting on each other.
- **Depends on:** none
- **Provides:** `core/` package (schema, models, manifest, IDs, secret patterns, SQL DDL, OpenAPI draft, decision API schema, **configuration layer and backend interfaces**), fixtures, Makefile, CI, compose skeleton, progress files.
- **Owns folders:** `core/`, `cli/` (skeleton), `deploy/` (skeleton), `fixtures/otlp/`, `fixtures/canary/`, root files.

---

## Tasks

### - [x] M00-T01 — Monorepo scaffold and tooling
Set up the `uv` workspace and the folder layout in `00-overview.md` section 4.

**Subtasks**
- [x] Root `pyproject.toml` with a `uv` workspace listing `core`, `sdk`, `sensors`, `models`, `server`, `scanner`, `cli`, `bridges/proxy`, `bridges/claude_code`, `evals`
- [x] Each package: `pyproject.toml`, `src/<pkg>/__init__.py`, `tests/unit/`, `tests/integration/`
- [x] `ruff` config (lint + format), `pytest` config with markers `unit`, `integration`, `sandbox`, `slow`
- [x] `.gitignore` (includes `.env`, `*.duckdb`, `data/`, `node_modules/`), `.env.example` (empty sections per module)
- [x] `README.md`, `DECISIONS.md` (first entries from the technical document's decision log), `EVALS.md` placeholder
- [x] `Makefile` targets: `check`, `lint`, `test` (with `M=Mxx` mapping to package paths), `demo-Mxx` stubs, `up`, `down`, `evals`, `demo`

**Test cases**
- [x] M00-T01-G1 `uv sync` on a clean checkout succeeds
- [x] M00-T01-G2 `make test M=M00` runs and passes
- [x] M00-T01-G3 `make lint` passes on the empty scaffold
- [x] M00-T01-B1 `make test M=M99` exits non-zero with a clear "unknown module" message
- [x] M00-T01-B2 A committed `.env` file is rejected by a pre-commit check

**Done when:** a fresh clone runs `uv sync && make check` green.

---

### - [x] M00-T02 — Core schema and models (`core/`)
Single source of truth for span attributes and data objects used by SDK, ingest, sensors, scanner and API.

**Subtasks**
- [x] `telltale_core.schema`: span attribute name constants (OTel GenAI + `telltale.*`) exactly as in LLD "Span schema"; `EventType` enum (`llm_call, tool_call, tool_result, shell, file_write, file_read, network, handoff, user_input`)
- [x] `telltale_core.models` (pydantic v2): `Evidence`, `Reading`, `Finding`, `FindingState`, `Severity`, `SensorContext`, `EndpointRecord`, `SessionRecord`, `SpanRecord`, `ScanReport`, `AgentReport`
- [x] `telltale_core.ids.endpoint_id(repo_id, file_path, symbol_path, call_kind) -> str` (`ep_` + 6 hex of sha256; `extend=True` gives 8)
- [x] JSON schema export of all models to `core/schemas/*.json` (`make schemas`)

**Test cases**
- [x] M00-T02-G1 `endpoint_id` is deterministic for identical inputs
- [x] M00-T02-G2 `endpoint_id` changes when symbol path changes, not when called with a different line-number argument (no such argument exists)
- [x] M00-T02-G3 Every model round-trips JSON → model → JSON unchanged
- [x] M00-T02-B1 `Reading` with confidence 1.5 raises a validation error
- [x] M00-T02-B2 `Finding` with an unknown state raises a validation error
- [x] M00-T02-B3 `endpoint_id` with an empty file path raises `ValueError`

**Done when:** all modules can import `telltale_core` models and constants.

---

### - [x] M00-T03 — Manifest schema (`telltale.yaml`)
**Subtasks**
- [x] Pydantic model for the manifest (version, repo, session source, endpoints with all fields from LLD "Endpoint IDs, naming and manifest")
- [x] `load_manifest(path)`, `save_manifest(path, manifest)` preserving key order and comments where possible (`ruamel.yaml`)
- [x] `merge_names(old, new)` that never overwrites `name_locked: true`
- [x] Default sensor profiles per endpoint kind (LLD table) as `default_profile(kind)`

**Test cases**
- [x] M00-T03-G1 Example manifest from the LLD loads and saves byte-identical apart from normalised whitespace
- [x] M00-T03-G2 `merge_names` keeps a locked human name when the LLM proposes a new one
- [x] M00-T03-G3 `default_profile("shell")` returns `destructive_command, secret_leak`
- [x] M00-T03-B1 Manifest with duplicate endpoint IDs fails validation
- [x] M00-T03-B2 Manifest with `version: 2` fails with "unsupported version"
- [x] M00-T03-B3 Missing file returns a clear error, not a stack trace

---

### - [x] M00-T04 — Shared secret patterns and canary fixtures
One pattern library used by SDK redaction (M01) and the secret-leak sensor (M04).

**Subtasks**
- [x] `telltale_core.patterns.SECRET_PATTERNS`: AWS access key, OpenAI key, Anthropic key, GitHub token, Slack token, Stripe key, Google API key, JWT, PEM private key, DB URL with password
- [x] `shannon_entropy(s)` and `high_entropy_tokens(text, min_len=20, threshold=4.5)`
- [x] `find_secrets(text) -> list[SecretMatch(type, start, end, hash8)]`
- [x] `fixtures/canary/secrets.yaml`: one fake value per pattern in a real format, plus known example keys for the allowlist test
- [x] `fixtures/canary/clean.yaml`: lookalike non-secrets (UUIDs, git SHAs, base64 images) for negative tests

**Test cases**
- [x] M00-T04-G1 Every canary secret is found with the right type
- [x] M00-T04-G2 `hash8` is stable for the same secret and differs across secrets
- [x] M00-T04-G3 Secret embedded mid-sentence and in JSON is found with correct offsets
- [x] M00-T04-B1 UUIDs and 40-char git SHAs in `clean.yaml` are not reported as secrets
- [x] M00-T04-B2 Empty string and non-string input return no matches without error
- [x] M00-T04-B3 A 1 MB input completes in under 200 ms

---

### - [x] M00-T05 — Storage DDL, API contract, decision API contract
**Subtasks**
- [x] `core/sql/schema.sql`: DuckDB DDL for `scans, endpoints, endpoint_name_history, sessions, spans, payloads, readings, findings, demo_jobs` (columns from LLD "Data model")
- [x] `core/api/openapi.yaml`: all REST endpoints from LLD "Server API and dashboard" with request/response schemas referencing core models; SSE event schema
- [x] `core/api/decide.yaml`: decision model `/v1/decide` request/response schema
- [x] Contract test helper: `assert_matches_openapi(response, path, method)`

**Test cases**
- [x] M00-T05-G1 `schema.sql` applies cleanly to an empty DuckDB file
- [x] M00-T05-G2 `openapi.yaml` validates with an OpenAPI 3.1 validator
- [x] M00-T05-G3 Example responses in the spec validate against their schemas
- [x] M00-T05-B1 Applying `schema.sql` twice is idempotent (`CREATE ... IF NOT EXISTS`)
- [x] M00-T05-B2 A response missing a required field fails `assert_matches_openapi`

---

### - [x] M00-T06 — Fixture spans (OTLP JSON)
Fixtures let M03, M04 and M06 build and test without a running SDK.

**Subtasks**
- [x] `fixtures/otlp/`: one file per scenario: `clean_session.json`, `secret_leak.json`, `destructive.json`, `loop.json`, `injection.json`, `test_tamper.json`, `admission.json`, `unfitted.json`, `claude_code_hooks.json`
- [x] Each fixture has a sidecar `*.expected.yaml` listing the findings sensors should produce (used by M04, M06, M14)
- [x] Spans use OpenInference-style and OpenLLMetry-style attribute variants in different files, to exercise normalisation
- [x] Generator script `fixtures/otlp/make_fixtures.py` so fixtures can be regenerated

**Test cases**
- [x] M00-T06-G1 Every fixture parses as valid OTLP JSON
- [x] M00-T06-G2 Every fixture has a matching `.expected.yaml`
- [x] M00-T06-G3 Regenerating fixtures produces identical files (deterministic IDs and timestamps)
- [x] M00-T06-B1 `make_fixtures.py --validate` fails on a hand-corrupted fixture

---

### - [x] M00-T07 — CLI skeleton, compose skeleton, CI, progress files
**Subtasks**
- [x] `cli/`: `telltale` entry point (Typer) with `--version` and placeholder groups `scan`, `run`, `report`, `demo`, `claude-code`, `install-hook`
- [x] `deploy/docker-compose.yml` with `otel-collector` (ports 4317/4318, debug exporter) and placeholders for `telltale-server`, `telltale-models`, `litellm-proxy`
- [x] `deploy/otel-collector.yaml` receiving OTLP and exporting to a file and to `telltale-server:8080/ingest/otlp`
- [x] GitHub Actions: lint + unit tests on PR; integration tests on main
- [x] `docs/progress/STATUS.md` and `docs/progress/Mxx.md` present (already provided in this plan)

**Test cases**
- [x] M00-T07-G1 `telltale --version` prints the version
- [x] M00-T07-G2 `make up` starts the collector and it accepts an OTLP test span (curl)
- [x] M00-T07-G3 CI workflow passes on the scaffold
- [x] M00-T07-B1 `telltale scan` (not yet implemented) exits with code 2 and "not implemented in this build"

---

### - [x] M00-T08 — Configuration layer and pluggable backends
Everything is configurable: storage, queue, compute (where sandboxes and jobs run), and every model. Demo defaults are local; production swaps a backend by config, not code.

**Subtasks**
- [x] `telltale_core.config`: one settings model (pydantic-settings) loaded from `telltale.config.yaml` → overridden by env vars (`TELLTALE__SECTION__KEY`) → overridden by CLI flags; `telltale config show` prints the effective config with secrets masked
- [x] Sections and demo defaults:
  - `storage.backend`: `duckdb` (default) | `postgres` | `clickhouse`; `storage.url`
  - `queue.backend`: `asyncio` (default) | `redis` | `kafka`; `queue.url`
  - `compute.runtime`: `docker` (default) | `local` (no sandbox, dev only) | `kubernetes`; resource caps, timeouts
  - `models.scanner`: LiteLLM model string for naming and custom patches
  - `models.judge`: LiteLLM model string for the offline baseline judge
  - `models.decision`: `url`, `model_path`, `adapter_path`, `device` (`cpu` default | `cuda`), per-question thresholds
  - `models.targets`: default model for demo targets (overridable per target in `targets.yaml`)
  - `proxy.mode`: `live` | `record` | `replay` (default `replay` for demo)
  - `claude_code.mode`: `headless` (default, `claude -p`) | `interactive`; `claude_code.model`, allowed tools, max turns; `claude_code.install_scope` (`project` default | `user` | `managed`) and `claude_code.managed_settings_path` (OS default) — see DECISIONS.md D-06
  - `retention.payload_days`, `server.host/port`, `sdk.enabled`, `sdk.payload_max_kb`
- [x] Backend interfaces in `core`: `StorageBackend`, `QueueBackend`, `ComputeRuntime` (protocols only); demo implementations live in their owning modules (M03 DuckDB, M09 asyncio queue, M12/M13 Docker runtime). Other backends may be stubs that raise `NotImplementedError` with a clear message.
- [x] `telltale.config.example.yaml` documenting every key; `.env.example` lists env equivalents for secrets only

**Test cases**
- [x] M00-T08-G1 Defaults load with no config file present
- [x] M00-T08-G2 Env var overrides file value; CLI flag overrides env var
- [x] M00-T08-G3 `telltale config show` masks API keys and URLs with passwords
- [x] M00-T08-B1 Unknown backend name (`storage.backend: mongo`) fails with the list of valid values
- [x] M00-T08-B2 Selecting a stub backend (`kubernetes`) fails at startup with "not implemented in this build", not at first use
- [x] M00-T08-B3 Invalid threshold (1.5) in `models.decision` fails validation

---

## Module demo — `make demo-M00`
```
$ make demo-M00
uv sync ............ ok
lint ............... ok
tests (core) ....... 30 passed
schemas exported ... 11 files
collector .......... up (4318) — test span accepted
telltale 0.1.0
```

## Acceptance
- [x] Fresh clone → `make check` green
- [x] `core/` contracts documented in `core/README.md` with one example per model
- [x] All other modules can import `telltale_core` and fixtures
- [x] STATUS.md lists all 16 modules
