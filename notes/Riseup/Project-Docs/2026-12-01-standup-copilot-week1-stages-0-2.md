---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/plans/2026-12-01-standup-copilot-week1-stages-0-2.md"
updated: 2026-12-11
---

> [!info] Mirrored from `docs/superpowers/plans/2026-12-01-standup-copilot-week1-stages-0-2.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Standup Copilot Week 1 (Stages 0–2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A hand-rolled agent that turns a standup transcript into validated JSON and a SQLite tracker via SubAPI, built in Clean Architecture (data / domain / presentation) with SOLID enforced, plus two framework spikes that feed the user's framework choice.

**Architecture:** `domain` holds the entities, rules, abstract repositories (ABCs) and use cases, and imports nothing from the other layers. `data` implements those abstractions (SQLite, JSONL tracer, SubAPI client, agent engines). `presentation` is the CLI plus `di.py`, the only place concrete classes are built. Agent engines are interchangeable behind `AgentEngine`.

**Tech Stack:** Python 3.13, `openai`, `pydantic` v2, `python-dotenv`, `dateparser`, `pytest`, SQLite (stdlib). Spikes add `langgraph`, `langchain-openai`, `openai-agents`.

**Spec:** `docs/superpowers/specs/2026-12-01-standup-copilot-week1-design.md` (§5.8 has the layers and the SOLID table)

**Out of scope here:** Stage 3 (framework engine, 10–15 eval cases, runner) and Stage 4 (ship). They get their own plan after the check-in.

## Global Constraints

- **Layering:**
  - `standup_copilot/domain/**` imports only stdlib, `pydantic`, `dateparser`, and `domain` itself.
  - `standup_copilot/data/**` must not import `presentation`.
  - Only `presentation/di.py` builds concrete `data` classes.
- **SOLID:**
  - Interfaces are `abc.ABC` with `@abstractmethod`.
  - Collaborators are injected through `__init__`; no class builds its own dependencies.
  - One responsibility per class. New tools and engines get new classes, never edits to existing branching.
- Model access only via SubAPI: base URL `http://127.0.0.1:8787/v1`, key `local-dev`, model from `OPENAI_MODEL` (default `claude`). Client: `max_retries=0`, `timeout=150`.
- Never send `temperature`, `top_p`, `max_tokens`, `max_completion_tokens`, `stop`, `seed`. Never combine `tools` with `response_format`.
- Owners/dates never guessed: unknown → the literal `"unknown"`. Every item's `source_quote` must be a substring of the transcript (normalised).
- Synthetic data only. No real names, companies, or secrets in code, transcripts, traces, or committed notes. Keys only in `.env`.
- `max_steps` default 12; failed submits allowed before giving up: 2.
- Tracker writes happen in the `ProcessTranscript` use case after a valid submit, never from a model tool.
- Runtime output goes to `data_store/` and `traces/` (gitignored). Env: `python3 -m venv .venv` + `pip`.

## Review Focus

1. Transcript with nothing actionable → `items: []` is a valid submit; nothing is written (Task 2, Task 5).
2. Tool call with missing/wrong-typed args (SubAPI doesn't validate) → error JSON back to the model, no exception (Task 3).
3. Curly quotes, em dashes, and extra whitespace between transcript and `source_quote` → still grounded (Task 1).
4. `update`/`resolved` with a `tracker_id` that doesn't exist → rejected back to the model, never inserted (Task 3, Task 5).
5. SubAPI down / 429 → one-line CLI error, trace file still written, exit 1 (Task 5, Task 6).

---

## File Structure

```text
standup_copilot/
  __init__.py  __main__.py                      # __main__ → presentation.cli.main()
  domain/
    entities/      extraction.py                 # ItemType, Status, ExtractedItem, Extraction
                   tracker_item.py               # TrackerItem
    rules/         grounding.py  dates.py  reconcile.py
    repositories/  tracker_repository.py         # TrackerReader, TrackerWriter (ABCs)
                   agent_engine.py               # AgentEngine ABC, AgentRequest, AgentOutcome
                   tracer.py                     # Tracer ABC
    usecases/      tools.py                      # Tool ABC + SearchTrackerTool, ListOpenItemsTool, ResolveDateTool
                   toolbox.py                    # Toolbox
                   submission_validator.py       # SubmissionValidator, SUBMIT_TOOL_NAME
                   process_transcript.py         # ProcessTranscript, RunResult
                   list_items.py                 # ListItems
  data/
    datasources/   llm_client.py                 # make_openai_client, model_name
    repositories/  in_memory_tracker_repository.py  sqlite_tracker_repository.py  jsonl_tracer.py
    mappers/       openai_tools.py               # Toolbox + submit → OpenAI tool JSON
    agents/        prompts.py  action_parser.py  raw_loop_engine.py
  presentation/    di.py  cli.py
tests/
  test_architecture.py
  domain/  data/  presentation/
  contracts/       tracker_repository_contract.py  agent_engine_contract.py
  fakes.py         # ScriptedLLM, RecordingTracer
scripts/smoke_tools.py
examples/ex01..ex05/
spikes/
```

---

### Task 0: Scaffold, layering guard, SubAPI, tool-calling smoke check

**Files:**
- Create: `requirements.txt` (`openai`, `pydantic>=2`, `python-dotenv`, `dateparser`, `pytest`), `.env.example`, `pytest.ini` (`testpaths = tests`, `pythonpath = .`), all package `__init__.py` files per the tree, `standup_copilot/data/datasources/llm_client.py`, `scripts/smoke_tools.py`, `tests/test_architecture.py`, `DECISIONS.md`

**Interfaces:**
- Produces:
  - `make_openai_client() -> openai.OpenAI`: reads `OPENAI_BASE_URL`, `OPENAI_API_KEY`; `max_retries=0`, `timeout=150`
  - `model_name() -> str`: `OPENAI_MODEL`, default `"claude"`
  - `load_dotenv()` is called in `presentation/di.py` (Task 6) and in the smoke script, **not** on import

- [ ] **Step 1:** `git init`; `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
- [ ] **Step 2: Write `tests/test_architecture.py`.** It walks every `.py` under each layer with `ast` and collects `import`/`from` targets starting with `standup_copilot.`.
  - `test_domain_imports_nothing_outward`: no `standup_copilot.data` or `standup_copilot.presentation` imports under `domain/`
  - `test_domain_has_no_io_libraries`: no `openai`, `sqlite3`, `langgraph`, `langchain`, or `agents` under `domain/`
  - `test_data_does_not_import_presentation`
  - `test_only_di_constructs_data_classes`: outside `presentation/di.py`, no `presentation` module imports `standup_copilot.data`
- [ ] **Step 3: Run** `.venv/bin/pytest tests/test_architecture.py -v`. Expected: PASS (empty packages). This guard stays green for every later task.
- [ ] **Step 4: SubAPI.**
  1. Clone the SubAPI repo (link in the local SubAPI vault note) to `~/Documents/subAPI`.
  2. In its `.env`, set `SUBAPI_DEFAULT_PROVIDER=claude`.
  3. Run `npm run doctor`, then `npm start` (background).
  4. Verify `curl -s localhost:8787/health`.
  5. If login fails, ask the user to run `! claude auth login`.
- [ ] **Step 5:** Write `.env.example` and the local `.env`: `OPENAI_BASE_URL=http://127.0.0.1:8787/v1`, `OPENAI_API_KEY=local-dev`, `OPENAI_MODEL=claude`, `TOOL_MODE=native`
- [ ] **Step 6:** Implement `llm_client.py`, then `scripts/smoke_tools.py`:
  - one tool `get_weather(city)`, prompt "What's the weather in Paris? Use the tool."
  - print `NATIVE_TOOL_CALLS=OK|FAIL` plus the raw message
  - send the tool result back and print the reply
- [ ] **Step 7:** Run the smoke script. Record the outcome and raw output in `DECISIONS.md` (`## 2026-12-01 — SubAPI tool calling`). Set `TOOL_MODE` in `.env` to `native` or `text`.
- [ ] **Step 8: Commit** `chore: scaffold clean-architecture layout, layering guard, SubAPI smoke check`

### Task 1: Domain entities and rules

**Files:** Create `domain/entities/extraction.py`, `domain/entities/tracker_item.py`, `domain/rules/grounding.py`, `domain/rules/dates.py`, `domain/rules/reconcile.py`; tests `tests/domain/test_entities.py`, `test_grounding.py`, `test_dates.py`, `test_reconcile.py`

**Interfaces:**
- Produces:
  - `ItemType = Literal["action","blocker","decision","risk"]`, `Status = Literal["new","update","resolved"]`
  - `ExtractedItem(BaseModel)`:
    - `type: ItemType`, `summary: str` (non-empty)
    - `owner: str = "unknown"`
    - `due_date: str | None`: ISO `YYYY-MM-DD` or `"unknown"`; `None` required unless `type=="action"`; for actions `None` becomes `"unknown"`
    - `source_quote: str` (non-empty), `status: Status = "new"`
    - `tracker_id: int | None = None`: required iff status ≠ `new`
  - `Extraction(BaseModel)`: `meeting_date: date`, `items: list[ExtractedItem]`
  - `TrackerItem(BaseModel)`:
    - `id: int | None`, `type: ItemType`, `summary`, `owner`, `due_date: str | None`
    - `state: Literal["open","resolved"]`, `first_seen: date`, `last_seen: date`, `source_quote`, `meeting_date: date`
  - `normalize(text: str) -> str`: lowercase, `‘’“”` → `'"`, `–—` → `-`, collapse whitespace
  - `ungrounded_items(ex: Extraction, transcript: str) -> list[int]`
  - `resolve_date(phrase: str, meeting_date: date) -> str`. Rules, in order (case-insensitive, strip leading "by/on/before"):
    1. `today`/`eod` → the meeting date
    2. `tomorrow` → +1 day
    3. weekday (optional `this`/`next`) → first occurrence strictly after the meeting date; `next` adds 7 days if that lands in the same ISO week
    4. `end of (the) week`/`eow` → first Friday on or after the meeting date
    5. else `dateparser.parse(phrase, settings={"RELATIVE_BASE": datetime(meeting_date), "PREFER_DATES_FROM": "future", "STRICT_PARSING": True})`
    6. else `"unknown"`
  - `new_tracker_item(item: ExtractedItem, meeting_date: date) -> TrackerItem`
  - `merge_update(existing: TrackerItem, item: ExtractedItem, meeting_date: date) -> TrackerItem`: incoming `"unknown"` owner or due_date never overwrites a known value
  - `mark_resolved(existing: TrackerItem, meeting_date: date) -> TrackerItem`. All three are pure and return new objects.

- [ ] **Step 1: Write failing tests**
  - entities:
    - `test_action_due_date_iso_or_unknown` (`"next Friday"` raises)
    - `test_non_action_due_date_must_be_none`
    - `test_update_requires_tracker_id`, `test_new_forbids_tracker_id`
    - `test_empty_items_is_valid`
  - grounding:
    - `test_grounding_handles_curly_quotes_and_whitespace`: transcript `Dana said “I’ll ship  the API — by Friday”`, quote `I'll ship the API - by Friday` → `[]`
    - `test_grounding_flags_invented_quote` → `[0]`
  - dates (meeting `2026-12-01`, a Tuesday), parametrised:
    - `by Friday→2026-12-04`, `tomorrow→2026-12-02`, `EOD→2026-12-01`, `end of week→2026-12-04`
    - `next Monday→2026-12-07`, `next Friday→2026-12-11`, `Dec 10→2026-12-10`
    - `soon`, `end of sprint`, `next week` → `unknown`
  - reconcile:
    - `test_merge_keeps_known_owner_when_incoming_unknown`
    - `test_merge_updates_last_seen_not_first_seen`
    - `test_mark_resolved_sets_state`
    - `test_rules_do_not_mutate_input`
- [ ] **Step 2: Run** `.venv/bin/pytest tests/domain -v`. Expected: FAIL
- [ ] **Step 3: Implement** the five modules
- [ ] **Step 4: Run** `.venv/bin/pytest -v`. Expected: PASS (architecture guard included)
- [ ] **Step 5: Commit** `feat(domain): entities, grounding, date and reconciliation rules`

### Task 2: Domain abstractions, in-memory repository, contract suites

**Files:**
- Create: `domain/repositories/tracker_repository.py`, `agent_engine.py`, `tracer.py`, `data/repositories/in_memory_tracker_repository.py`
- Tests: `tests/contracts/tracker_repository_contract.py`, `tests/data/test_in_memory_tracker_repository.py`, `tests/fakes.py`

**Interfaces:**
- Produces (all `ABC`):
  - `TrackerReader`: `get(id: int) -> TrackerItem | None`; `search(query: str, type: ItemType | None = None, limit: int = 10) -> list[TrackerItem]` (case-insensitive on summary or owner); `list_open(type: ItemType | None = None) -> list[TrackerItem]`
  - `TrackerWriter`: `add(item: TrackerItem) -> int`; `save(item: TrackerItem) -> None` (raises `KeyError` if the id is unknown); `seed(items: list[TrackerItem]) -> None` (keeps the given ids)
  - `TrackerRepository(TrackerReader, TrackerWriter)`: adds `all() -> list[TrackerItem]`
  - `Tracer`: `log(kind: Literal["model","tool","submit","error"], name: str, input: Any, output: Any, tokens_in: int | None = None, tokens_out: int | None = None, latency_ms: int | None = None, error: str | None = None) -> None`; `summary() -> dict` (keys `steps, model_calls, tool_calls, tokens_in, tokens_out, latency_ms`); property `location: str`
  - `AgentRequest` (frozen dataclass): `transcript: str`, `meeting_date: date`, `max_steps: int = 12`
  - `AgentOutcome` (dataclass): `extraction: Extraction | None`, `steps: int`, `error: str | None`
  - `AgentEngine`: `run(request: AgentRequest, toolbox: "Toolbox", validator: "SubmissionValidator", tracer: Tracer) -> AgentOutcome`. Must never raise for model or transport failures; it returns `error` instead.
  - `InMemoryTrackerRepository(TrackerRepository)`
  - `tests/fakes.py`: `RecordingTracer(Tracer)` (keeps a list of entries), `ScriptedLLM` (filled in Task 4)
  - `tests/contracts/tracker_repository_contract.py`: class `TrackerRepositoryContract` with abstract fixture `repo`. Tests:
    - `test_add_then_get`
    - `test_search_owner_case_insensitive`
    - `test_list_open_excludes_resolved`
    - `test_save_unknown_id_raises_keyerror`
    - `test_seed_preserves_ids`
    - `test_search_respects_limit`

- [ ] **Step 1: Write** the contract suite, plus `TestInMemoryTrackerRepository(TrackerRepositoryContract)` providing `repo`
- [ ] **Step 2: Run** `.venv/bin/pytest tests/data/test_in_memory_tracker_repository.py -v`. Expected: FAIL
- [ ] **Step 3: Implement** the ABCs, dataclasses, and `InMemoryTrackerRepository`. Use `TYPE_CHECKING` imports for `Toolbox`/`SubmissionValidator` to avoid cycles.
- [ ] **Step 4: Run** `.venv/bin/pytest -v`. Expected: PASS
- [ ] **Step 5: Commit** `feat(domain): repository, tracer and engine abstractions with contract suite`

### Task 3: Domain use cases: tools, toolbox, submission validator

**Files:** Create `domain/usecases/tools.py`, `toolbox.py`, `submission_validator.py`; tests `tests/domain/test_tools.py`, `test_toolbox.py`, `test_submission_validator.py`

**Interfaces:**
- Consumes: `TrackerReader`, `resolve_date`, `Extraction`, `ungrounded_items` (Tasks 1–2)
- Produces:
  - `Tool(ABC)`: `name: str`, `description: str`, `args_model: type[BaseModel]` (class attributes); `run(args: BaseModel) -> dict` (abstract)
  - Concrete tools:
    - `SearchTrackerTool(reader: TrackerReader)`: args `query: str`, `type: ItemType | None = None`; returns `{"items": [...]}`
    - `ListOpenItemsTool(reader: TrackerReader)`: args `type: ItemType | None = None`; returns `{"items": [...]}`
    - `ResolveDateTool()`: args `phrase: str`, `meeting_date: date`; returns `{"date": "..."}`
  - `Toolbox(tools: Sequence[Tool])`:
    - `specs() -> list[Tool]`
    - `execute(name: str, raw_args: dict) -> str`: JSON string. Unknown tool or `ValidationError` → `{"error": "<name>: <message>"}`. Never raises.
  - `SUBMIT_TOOL_NAME = "submit_extraction"`
  - `SubmissionValidator(reader: TrackerReader)`:
    - `schema() -> dict` (`Extraction.model_json_schema()`)
    - `validate(raw: dict, transcript: str) -> tuple[Extraction | None, list[str]]`. Error strings:
      - pydantic messages
      - `"item <i>: source_quote not found in transcript"`
      - `"item <i>: tracker_id <id> does not exist"`

- [ ] **Step 1: Write failing tests** (use `InMemoryTrackerRepository` as the reader)
  - `test_toolbox_runs_search`
  - `test_toolbox_missing_arg_returns_error_json`: `execute("search_tracker", {})`
  - `test_toolbox_wrong_type_returns_error_json`: `{"query": 5}`
  - `test_toolbox_unknown_tool_returns_error_json`
  - `test_toolbox_accepts_new_tool_without_modification` (OCP): a test-local `EchoTool` registered → executes
  - `test_validator_empty_items_ok`
  - `test_validator_flags_ungrounded`
  - `test_validator_flags_unknown_tracker_id`
  - `test_validator_reports_schema_errors_without_raising`
  - `test_tools_depend_only_on_reader`: constructing `SearchTrackerTool` with a reader-only stub works
- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `.venv/bin/pytest -v`. Expected: PASS
- [ ] **Step 5: Commit** `feat(domain): tools, toolbox and submission validator`

### Task 4: Data layer: SQLite repository, JSONL tracer, OpenAI mapper

**Files:**
- Create: `data/repositories/sqlite_tracker_repository.py`, `data/repositories/jsonl_tracer.py`, `data/mappers/openai_tools.py`
- Tests: `tests/data/test_sqlite_tracker_repository.py`, `test_jsonl_tracer.py`, `test_openai_tools.py`

**Interfaces:**
- Consumes: `TrackerRepository`, `Tracer`, `Toolbox`, `SubmissionValidator`, `SUBMIT_TOOL_NAME`
- Produces:
  - `SqliteTrackerRepository(TrackerRepository)`: `__init__(path: str | Path)` (`":memory:"` allowed; creates parent dir and table `items` with the `TrackerItem` columns)
  - `JsonlTracer(Tracer)`: `__init__(engine: str, directory: Path = Path("traces"))` → file `<YYYYmmdd-HHMMSS>-<engine>.jsonl`; each line `{step, kind, name, input, output, tokens_in, tokens_out, latency_ms, error}`; `default=str`
  - `to_openai_tools(toolbox: Toolbox, validator: SubmissionValidator) -> list[dict]`: `{"type":"function","function":{"name","description","parameters": args_model.model_json_schema()}}` per tool, plus the submit tool built from `validator.schema()`

- [ ] **Step 1: Write failing tests**
  - `TestSqliteTrackerRepository(TrackerRepositoryContract)` with a `tmp_path` db (LSP: same suite as in-memory)
  - `test_sqlite_persists_across_instances`
  - `test_jsonl_lines_numbered` and `test_summary_ignores_none` (`tmp_path`)
  - `test_mapper_includes_all_tools_and_submit`: names == `{"search_tracker","list_open_items","resolve_date","submit_extraction"}`
  - `test_mapper_parameters_are_json_schema_objects`
- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `.venv/bin/pytest -v`. Expected: PASS
- [ ] **Step 5: Commit** `feat(data): sqlite repository, jsonl tracer, openai tool mapper`

### Task 5: Raw loop engine, ProcessTranscript use case, engine contract

**Files:**
- Create: `data/agents/prompts.py`, `data/agents/action_parser.py`, `data/agents/raw_loop_engine.py`, `domain/usecases/process_transcript.py`, `domain/usecases/list_items.py`
- Tests: `tests/contracts/agent_engine_contract.py`, `tests/data/test_action_parser.py`, `tests/data/test_raw_loop_engine.py`, `tests/domain/test_process_transcript.py`; fill in `tests/fakes.py::ScriptedLLM`

**Interfaces:**
- Consumes: everything above; `openai` exceptions
- Produces:
  - `system_prompt(tool_mode: Literal["native","text"]) -> str`. Content:
    - the four item types, and never guess owner/date
    - use `resolve_date` for relative dates; search the tracker before `update`/`resolved`
    - copy `source_quote` verbatim; finish with `submit_extraction`
    - text mode adds: reply with exactly one JSON object `{"tool": "<name>", "args": {...}}` per turn
  - `ParsedAction` (dataclass): `tool: str`, `args: dict`
  - `parse_action(content: str | None) -> ParsedAction | None`: strips ```json fences and takes the first JSON object. `{"tool","args"}` → as-is; an object with `items` → `ParsedAction("submit_extraction", obj)`; else `None`.
  - `RawLoopEngine(AgentEngine)`: `__init__(client, model: str, tool_mode: Literal["native","text"], mapper=to_openai_tools)`. `run(...)` behaviour:
    - Messages = system + user `Meeting date: <iso>\n\nTranscript:\n<text>`.
    - Native mode sends `tools=`; text mode sends none.
    - Each model call logs `kind="model"` with `usage` and latency.
    - Native `tool_calls`, or `parse_action` on the content, give the action.
    - A tool → `toolbox.execute` → appended as a `tool` message (text mode: a `user` message `TOOL RESULT <name>: <json>`).
    - Submit → `validator.validate`. Errors go back to the model as the tool result; after the 2nd failed submit → `error="submit validation failed: <errors>"`. Valid → return the outcome.
    - No action → user nudge `Call submit_extraction with your result.`
    - `max_steps` exhausted → `"max_steps reached"`.
    - `openai.APIConnectionError`/`APIStatusError` → `error="model unavailable: <detail>"`, logged as `kind="error"`.
  - `RunResult` (dataclass): `extraction: Extraction | None`, `writes: dict[str, list[int]]` (`inserted`/`updated`/`resolved`), `steps: int`, `trace_location: str`, `error: str | None`
  - `ProcessTranscript(engine: AgentEngine, toolbox: Toolbox, validator: SubmissionValidator, writer: TrackerWriter, reader: TrackerReader, tracer: Tracer)`: `execute(request: AgentRequest) -> RunResult`. Runs the engine; on success applies each item with `new_tracker_item` + `writer.add`, `merge_update` + `writer.save`, or `mark_resolved` + `writer.save` (via `reader.get`). On error, writes nothing.
  - `ListItems(reader: TrackerReader)`: `execute(open_only: bool) -> list[TrackerItem]`
  - `ScriptedLLM`: `.chat.completions.create(**kw)` pops the next scripted response (a `SimpleNamespace` with `choices[0].message.content/.tool_calls`, `usage`) or raises a scripted exception. It records each `kw`.
  - `AgentEngineContract` (abstract fixture `make_engine(script) -> AgentEngine`):
    - `test_search_then_submit_returns_extraction`
    - `test_empty_submit_ok`
    - `test_ungrounded_rejected_then_fixed`: the 2nd request's last message contains `not found in transcript`
    - `test_unknown_tracker_id_fails_after_two_submits`
    - `test_max_steps`: always `list_open_items` → `"max_steps reached"`, `steps == 12`
    - `test_transport_error_returns_clean_error`

- [ ] **Step 1: Write failing tests**
  - `TestRawLoopEngineNative(AgentEngineContract)`, `TestRawLoopEngineText(AgentEngineContract)`
  - `test_text_mode_sends_no_tools`
  - `test_requests_have_no_forbidden_params`: no `temperature`, `max_tokens`, or `response_format`
  - `test_parse_action_fenced_submit`, `test_parse_action_tool_object`, `test_parse_action_plain_text_none`
  - `test_process_transcript_writes_new_update_resolved`: seeded repo id 1 open blocker, id 2 action; the fake engine returns new + update(2) + resolved(1) → `writes == {"inserted":[3],"updated":[2],"resolved":[1]}`
  - `test_process_transcript_error_writes_nothing`
  - `test_process_transcript_empty_extraction_writes_nothing`
- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `.venv/bin/pytest -v`. Expected: PASS
- [ ] **Step 5: Commit** `feat: raw loop engine, ProcessTranscript use case, engine contract suite`

### Task 6: Presentation (DI + CLI), five examples, live run, Stage 1 notes

**Files:** Create `presentation/di.py`, `presentation/cli.py`, `standup_copilot/__main__.py`, `tests/presentation/test_cli.py`, `examples/ex01..ex05/`, `README.md`; modify `DECISIONS.md`

**Interfaces:**
- Consumes: all of the above
- Produces:
  - `di.build_process_transcript(db_path: Path, engine_name: str, model: str | None, trace_dir: Path = Path("traces")) -> tuple[ProcessTranscript, TrackerRepository]`
    - calls `load_dotenv()`
    - builds `SqliteTrackerRepository`, the three tools, `Toolbox`, `SubmissionValidator`, `JsonlTracer(engine_name)`
    - selects the engine from the registry `ENGINES: dict[str, Callable[[], AgentEngine]]` (only `"raw"` for now; Stage 3 adds one entry here and touches nothing else)
  - `di.build_list_items(db_path: Path) -> ListItems`
  - `cli.main(argv: list[str] | None = None) -> int`:
    - `run <transcript> --date YYYY-MM-DD [--model] [--db data_store/tracker.db] [--engine raw] [--seed seed.json] [--max-steps 12]`: prints the extraction JSON, writes, trace summary, and trace path. Returns 0, or 1 with `error: <msg>` on stderr.
    - `tracker list [--open] [--db]`
    - `--seed` loads `TrackerItem` JSON into the repo via `seed`.

- [ ] **Step 1: Write failing tests**
  - `test_cli_run_with_fake_engine`: monkeypatch `di.ENGINES["raw"]` with a fake engine returning a fixed extraction → exit 0, stdout has `"inserted"`
  - `test_cli_run_error_exit_1`
  - `test_cli_tracker_list_open`
- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement** `di.py`, `cli.py`, `__main__.py`
- [ ] **Step 4: Run** `.venv/bin/pytest -v`. Expected: PASS
- [ ] **Step 5: Write 5 synthetic transcripts.** Fictional team, fictional product "Larkspur", 150–400 words each. Each folder gets an `expected.md` with the meeting date and the expected items in plain language:
  - ex01: happy path
  - ex02: unclear owner
  - ex03: vague dates plus "by Thursday"
  - ex04: `seed.json` blocker id 1 gets resolved
  - ex05: `seed.json` action id 1 is duplicated → `update`, plus a risk
- [ ] **Step 6: Live run** each against SubAPI with `--db data_store/ex0N.db`. Compare to `expected.md` by hand. Record pass/fail plus tokens and latency in `DECISIONS.md`.
- [ ] **Step 7: Error check:** stop SubAPI, run ex01 → `error: model unavailable…`, exit 1, trace file exists. Restart SubAPI.
- [ ] **Step 8: README.md:**
  - problem statement and the "why an agent" paragraph (spec §1)
  - an architecture section: the data/domain/presentation diagram and the SOLID table from spec §5.8
  - setup, how to run, the 5 examples
- [ ] **Step 9: DECISIONS.md:** the `Clean Architecture + SOLID` choice (user decision) and a `Stage 1 — raw loop` entry on what was tedious to hand-roll
- [ ] **Step 10: Commit** `feat(presentation): CLI and DI wiring, five examples, README`

### Task 7: Spike A: LangGraph engine (≤2h, throwaway)

**Files:** Create `requirements-spikes.txt` (`langgraph`, `langchain-openai`, `openai-agents`), `spikes/langgraph_engine.py`, `spikes/run_spike.py`

**Interfaces:**
- Consumes: the `AgentEngine` ABC, `Toolbox`, `SubmissionValidator`, `system_prompt`
- Produces: `LangGraphEngine(AgentEngine)`, so the spike runs through the real `ProcessTranscript`. `spikes/run_spike.py --engine langgraph|agents_sdk <transcript> --date` wires it like `di.py`. Do not edit package code.

- [ ] **Step 1:** `.venv/bin/pip install -r requirements-spikes.txt`
- [ ] **Step 2:** Build the engine:
  - a `StateGraph` with an agent node: `ChatOpenAI(base_url, api_key, model, max_retries=0, timeout=150).bind_tools(to_openai_tools(...))`
  - a tool node that calls `toolbox.execute`
  - a route that ends on `submit_extraction` and validates via `validator`
  - `recursion_limit=12`
- [ ] **Step 3:** Run ex01 and ex04. Optionally run `AgentEngineContract` against it. Record:
  - whether `bind_tools` works through SubAPI
  - lines of code
  - fit with the `AgentEngine` interface
  - how state, retries and validation felt
  - trace fit
  - time spent
- [ ] **Step 4: Commit** `spike: langgraph engine via SubAPI`

### Task 8: Spike B: OpenAI Agents SDK engine (≤2h, throwaway)

**Files:** Create `spikes/agents_sdk_engine.py`

- [ ] **Step 1:** Build `AgentsSdkEngine(AgentEngine)`:
  - `Agent` with `OpenAIChatCompletionsModel(model, openai_client=AsyncOpenAI(base_url, api_key, max_retries=0, timeout=150))`
  - call `set_tracing_disabled(True)`
  - `FunctionTool`s adapted from `toolbox.specs()`
  - submit as a tool with `tool_use_behavior={"stop_at_tool_names": ["submit_extraction"]}`; use `output_type` only if it doesn't send `response_format` together with tools
- [ ] **Step 2:** Run ex01 and ex04. Record the same measures as Task 7, plus which output mode worked.
- [ ] **Step 3: Commit** `spike: openai agents sdk engine via SubAPI`

### Task 9: Comparison and check-in

**Files:** Modify `DECISIONS.md`; vault note `Framework-Spike-Results.md` (via the obsidian MCP)

- [ ] **Step 1:** Write a `Stage 2 — framework spikes` table: one row each for raw, LangGraph, and Agents SDK. Columns:
  - works via SubAPI
  - lines of code
  - `AgentEngine` fit
  - validation fit
  - trace fit
  - Week 2 fit (memory/guardrails)
  - Week 3 fit (model swap)
  - notes

  End with a recommendation and its reason.
- [ ] **Step 2:** Create the vault note `Framework-Spike-Results.md` summarising the table. Link it from the index and `Work-Log.md`.
- [ ] **Step 3: Commit** `docs: framework spike comparison`
- [ ] **Step 4: STOP. Check-in:** present the table and ask the user to pick the framework. Do not start Stage 3.
