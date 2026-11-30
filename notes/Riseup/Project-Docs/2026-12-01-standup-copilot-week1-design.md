---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/specs/2026-12-01-standup-copilot-week1-design.md"
updated: 2026-12-04
---

> [!info] Mirrored from `docs/superpowers/specs/2026-12-01-standup-copilot-week1-design.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Standup Copilot — Week 1 (Framework) Design

- **Date:** 2026-12-01
- **Due:** Fri 2026-12-04, 6 PM IST (`bootcamp-submit`) · Show & tell Sat 2026-12-05
- **Sources:** `notes/Riseup/Standup-Copilot-Project-Plan.md`, `notes/Riseup/Engineering-3-Week-Playbook.md`, `notes/Riseup/SubAPI-Setup-and-Guide.md`

## 1. Intent and why

Standups produce action items, blockers, decisions, and risks that get lost. Standup Copilot reads a standup transcript, extracts that work as structured JSON, and stores it in a tracker so it can be followed across days.

This is the user's Rise Up 2027 bootcamp project. Week 1 is graded on: **a clear problem, a reasoned framework choice, and an agent that works end to end**. Weeks 2 (harness) and 3 (evals + model swap) build on this same codebase, so Week 1 choices should not block them.

**Why an agent and not one LLM call:** extraction alone could be one call, but the output must be reconciled with what is already tracked (is this blocker new, still open, or now resolved?) and relative dates ("by Friday", "end of sprint") must be resolved against the meeting date. Both need the model to look things up mid-task and act on the results.

## 2. Goals, non-goals, anti-goals

**Goals (Week 1)**
- `transcript → agent → validated JSON → SQLite tracker`, runnable from the CLI.
- A hand-rolled agent loop (Tuesday) and a LangGraph rebuild (Thursday), with the framework choice reasoned in `DECISIONS.md`.
- Every run writes a step-by-step trace (model calls, tool calls, results, tokens, latency).
- 10–15 synthetic eval cases with a simple pass/fail runner.
- `README.md` + `DECISIONS.md` meeting the playbook's expectations; works from a fresh clone.

**Non-goals (later weeks)**
- Cross-day blocker memory ("open for 3 standups"), calendar tool, glossary/roster, PII scrubbing, accept/reject feedback (Week 2).
- Precision/recall metrics, LLM-as-judge, 50+ cases, model-swap scorecard (Week 3).
- Any UI beyond the CLI.

**Anti-goals (failure even if it "works")**
- Inventing owners or dates. Unknown must be `"unknown"`.
- Items not grounded in the transcript (every item carries a source quote).
- Any real customer/company data, names, or secrets anywhere in the repo, traces, or notes.
- Keys in code (only `.env`).

## 3. Constraints

- **Model access: SubAPI** (user's choice). OpenAI-compatible Chat Completions at `http://127.0.0.1:8787/v1`, key `local-dev`, model e.g. `claude` (Sonnet, low effort) or `claude/haiku`.
  - Tool calling is **experimental**; argument schemas are **not validated** by SubAPI → validate every tool argument in code.
  - **Cannot combine `tools` with `response_format`** → final output is delivered via a `submit_extraction` tool, not JSON mode.
  - Rejects `temperature`, `max_tokens`, etc. (400) → don't send them.
  - Stateless; ~0.8k token overhead per call; concurrency 2; client `max_retries=0`, `timeout=150`.
  - SubAPI is **not yet installed** on this machine; setting it up is step 0.
- **Environment:** macOS, Python 3.13, Node 25 (for SubAPI). No `uv`; use `python3 -m venv` + `pip`.
- **Data:** synthetic only.
- **Playbook rhythm:** Tue raw loop → Wed spike 2 frameworks (≤2h each) → Thu rebuild + evals → Fri ship.

## 4. Approaches

| Option | Summary | Trade-off |
|---|---|---|
| **A. Python, raw loop → LangGraph** ✅ chosen | OpenAI SDK raw loop; spike LangGraph vs OpenAI Agents SDK; rebuild in LangGraph | Clean SubAPI fit via `ChatOpenAI(base_url=…)`; graph state suits Week 2 memory; best eval ecosystem for Week 3. More boilerplate than Agents SDK. |
| B. Python, raw loop → OpenAI Agents SDK | Less boilerplate, built-in tracing | Defaults to Responses API (SubAPI returns 501); must force Chat Completions mode — friction. |
| C. TypeScript (Vercel AI SDK / LangGraph.js) | Same shape in TS | Weaker eval/data tooling for Week 3; only worth it for a TS-first team. |

Also decided by the user: **SubAPI over an Anthropic API key** (no key/budget needed; rules out Claude Agent SDK).

The Wednesday spike still compares LangGraph and OpenAI Agents SDK honestly; if the spike shows LangGraph is clearly worse, the choice can change and gets recorded in `DECISIONS.md`.

## 5. Design

### 5.1 Data model (Pydantic)

```text
ExtractedItem
  type:          "action" | "blocker" | "decision" | "risk"
  summary:       str  (one sentence)
  owner:         str | "unknown"          # never guessed
  due_date:      ISO date | "unknown"     # actions only; null for others
  source_quote:  str  (verbatim span from transcript)
  status:        "new" | "update" | "resolved"
  tracker_id:    int | null               # set when status is update/resolved

Extraction
  meeting_date:  ISO date
  items:         list[ExtractedItem]
```

Code-side checks after the model submits: schema valid; `source_quote` is a substring of the transcript (whitespace/case-normalised) — fail → item rejected and the error returned to the model once; `tracker_id` exists when status ≠ `new`.

### 5.2 Tools

| Tool | Purpose | Notes |
|---|---|---|
| `search_tracker(query, type?)` | Find existing items by keyword/owner | Read-only; returns ≤10 rows |
| `list_open_items(type?)` | Open blockers/actions | Read-only |
| `resolve_date(phrase, meeting_date)` | "by Friday" → ISO date or `"unknown"` | Deterministic Python (`dateparser` + rules); vague phrases ("soon") → `"unknown"` |
| `submit_extraction(extraction)` | Final answer; ends the loop | Validated by Pydantic; validation errors returned to the model to fix (max 2 retries) |

Writes to the tracker happen **in code after a successful submit**, not as a model tool (keeps writes deterministic; Week 2 adds confirmation for writes).

### 5.3 Loop

```text
system prompt + transcript + meeting_date
  → model call (tools)
  → tool calls? run them (args validated) → append results → repeat
  → submit_extraction? validate → write to tracker → done
  → max_steps (default 12) hit → stop with error + partial trace
```

Tuesday: this loop is hand-written on the `openai` SDK (`agent_raw.py`). Thursday: same tools and prompt in LangGraph (`agent_graph.py`). Both exposed by the CLI via `--engine raw|graph` so they can be compared.

**Tool-calling check (first build step after SubAPI setup):** a smoke script confirms `tool_calls` round-trip through SubAPI with both the raw `openai` client and LangGraph `bind_tools`. If tool calling doesn't work, the agent switches to a text protocol: the model replies with a JSON action (`{"tool": ..., "args": ...}`), parsed and validated in code; the loop, tools, and traces stay the same. Recorded in `DECISIONS.md`.

**Tool-call fallback:** because SubAPI tool calling is experimental, if the model replies with plain text containing JSON instead of a tool call, the loop parses it as a `submit_extraction` attempt. Recorded in `DECISIONS.md` if it is needed.

### 5.4 Tracker

SQLite file `data_store/tracker.db`, one `items` table (id, type, summary, owner, due_date, status, first_seen, last_seen, source_quote, meeting_date). `new` → insert; `update` → update fields + `last_seen`; `resolved` → status=resolved. Seeded fixtures for eval cases that reference prior items.

### 5.5 Traces

One JSONL file per run in `traces/<timestamp>-<engine>.jsonl`. Each line is a step: `{step, kind: model|tool, name, input, output, tokens_in, tokens_out, latency_ms, error}`. Token counts come from the response `usage` when SubAPI returns it, else `null`. The CLI prints a short trace summary at the end.

### 5.6 CLI

```text
python -m standup_copilot run <transcript.txt> --date 2026-12-01 [--engine graph] [--model claude/haiku]
python -m standup_copilot tracker list [--open]
python -m standup_copilot eval [--engine graph]
```

### 5.7 Evals (Week 1 scope)

- 10–15 synthetic transcripts in `evals/cases/<id>/` with `transcript.txt`, `expected.json`, optional `seed.json` (tracker state before the run).
- Generated with an LLM for a made-up project, then **hand-checked labels**. Planted tricky cases: unclear owner, blocker resolved, vague date, decision vs. action ambiguity, duplicate of an existing tracker item.
- Pass/fail per case: expected items each matched (same type + owner + due_date + **status**, and **tracker_id** for update/resolved items; summary fuzzy-match ≥ threshold) and no extra items beyond 1 tolerance. Seed fixtures use fixed tracker IDs so reconciliation is gradable, and the runner also checks tracker state after the run (no duplicate rows, resolved blockers closed). Report a table + overall pass rate.

### 5.8 Repo layout: Clean Architecture (user decision)

Three layers: **data / domain / presentation** (user decision). `domain` is the core and imports nothing from the other two; `data` implements domain interfaces; `presentation` is the entry point and the only place that wires data into domain (dependency injection). Enforced by `tests/test_architecture.py`.

```text
presentation ──► domain ◄── data
      └──────(DI wiring)──────┘
```

| Layer | Holds | May import |
|---|---|---|
| `domain/` | **entities** (`Extraction`, `ExtractedItem`, `TrackerItem`); **rules** (grounding check, date resolution, reconciliation merge); **repositories** = abstract interfaces (`TrackerRepository`, `AgentEngine`, `Tracer`); **usecases** (`ProcessTranscript`, `ListItems`, the framework-neutral `Toolbox` and `SubmissionValidator`) | stdlib, pydantic, dateparser |
| `data/` | **repository implementations** (`SqliteTrackerRepository`, `JsonlTracer`); **datasources** (SubAPI/OpenAI client); **agents** (raw loop now, the chosen framework in Stage 3, each implementing `AgentEngine`); **mappers** (domain tool specs → OpenAI tool JSON) | domain, third-party |
| `presentation/` | CLI and `di.py` (composition root) | domain, data |

The agent engine is a domain interface: the raw loop and the framework rebuild are interchangeable implementations, so `--engine raw|<framework>` swaps them without touching use cases, and Week 3 model swaps are config-only.

**SOLID, strictly (user decision).** Every class is checked against these in review:

| Principle | How it shows up here |
|---|---|
| **S**ingle responsibility | One reason to change per class: `Toolbox` only dispatches tools; `SubmissionValidator` only validates submits; `ProcessTranscript` only orchestrates; repositories only persist; the reconciliation merge is a domain rule, not repository code; mappers only convert formats; the tracer only records. |
| **O**pen/closed | Each tool is its own `Tool` class registered in the `Toolbox`, so new tools don't edit existing code. New engines (the Stage 3 framework) implement `AgentEngine`, and new storage implements the repository interfaces, without touching the use cases. |
| **L**iskov substitution | Every implementation of an interface passes one shared contract test suite: `InMemoryTrackerRepository` and `SqliteTrackerRepository` run the same tests, and every `AgentEngine` runs the same engine contract tests against a scripted fake LLM. |
| **I**nterface segregation | The tracker is split into `TrackerReader` (get/search/list_open) and `TrackerWriter` (add/save/seed). The read-only tools depend only on `TrackerReader`, so they can't write. `Tracer` is one method plus `summary`. |
| **D**ependency inversion | Use cases and engines depend on `abc.ABC` interfaces in `domain/`. Concrete classes are built only in `presentation/di.py`, and no module creates its own collaborators. Enforced by `tests/test_architecture.py`: `domain` never imports `data` or `presentation`, and `data` never imports `presentation`. |

Folder layout in the root `standup_copilot/` package:

```text
StandupCopilot/
  README.md  DECISIONS.md  .env.example  .gitignore  requirements.txt
  standup_copilot/
    domain/
      entities/       extraction.py  tracker_item.py
      rules/          grounding.py  dates.py  reconcile.py
      repositories/   tracker_repository.py  agent_engine.py  tracer.py
      usecases/       toolbox.py  submission_validator.py  process_transcript.py  list_items.py
    data/
      datasources/    llm_client.py
      repositories/   sqlite_tracker_repository.py  jsonl_tracer.py
      agents/         prompts.py  raw_loop_engine.py
      mappers/        openai_tools.py
    presentation/
      cli.py  di.py
    __main__.py
  evals/  cases/  run_evals.py
  tests/  domain/  data/  presentation/  test_architecture.py
  data_store/ traces/   # gitignored runtime output (renamed from data/ to avoid clashing with the data layer)
  notes/Riseup/     # Obsidian vault; the 6 original reference notes are gitignored (user decision),
                    # Work-Log, Project-Docs mirrors and new notes are committed (no real names)
```

`.env`: `OPENAI_BASE_URL`, `OPENAI_API_KEY=local-dev`, `OPENAI_MODEL=claude`.

## 5.9 Build stages (user decision: staged, with a check-in)

| Stage | Work | Ends with |
|---|---|---|
| 0 | SubAPI setup + tool-calling smoke check; venv, `.env`, `git init`, schema, tools, tracker, traces, unit tests | Smoke check result recorded |
| 1 | Hand-rolled loop (`agent_raw.py`) end to end; first 5 example transcripts; `DECISIONS.md` notes on what was tedious | Raw demo works |
| 2 | Spike LangGraph and OpenAI Agents SDK (≤2h each, code kept in `spikes/`) | Comparison written to `DECISIONS.md` |
| **Check-in** | **User picks the framework from the spike results** | Choice recorded |
| 3 | Rebuild in the chosen framework (`agent_graph.py` or equivalent); 10–15 eval cases + runner; README | Eval pass rate |
| 4 | Fix worst failures, fresh-clone check, reflection in `DECISIONS.md`, Saturday write-up note | Ready for `bootcamp-submit` |

Stage 3 must not assume LangGraph until the check-in; module names follow the chosen framework.

## 6. Decisions made by Claude (user can override)

- Python package + CLI; `venv` + `pip`; `requirements.txt`.
- SQLite over JSON for the tracker (dedupe queries, Week 2 memory).
- Writes in code after submit, not via a model tool.
- `resolve_date` as a deterministic tool.
- `source_quote` grounding check as the anti-hallucination guard from day one.
- JSONL traces, hand-rolled (no external tracing service).
- Default dev model `claude` (Sonnet, low effort) to conserve allowance; `claude/haiku` for eval runs.
- The project folder isn't a git repo yet; it will be `git init`'d (the bootcamp needs commits). Pushing to the bootcamp repo is done via `bootcamp-submit`.

## 7. Left to the builder

- Exact prompt wording.
- Fuzzy-match threshold for eval summaries.
- Internal structure of the LangGraph graph (single agent node + tool node is the expected default).
- Unit test details.

## 8. Open items outside the build

- `bootcamp-submit` install + `check` (Monday task, not yet done).
- SubAPI clone/setup (repo link in the local SubAPI note).
- Saturday write-up (`notes/Riseup/Saturday-Write-up-Template.md`).
