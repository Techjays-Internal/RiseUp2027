---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/plans/2026-12-01-standup-copilot-week1-stages-3-4.md"
updated: 2026-12-11
---

> [!info] Mirrored from `docs/superpowers/plans/2026-12-01-standup-copilot-week1-stages-3-4.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Standup Copilot Week 1 (Stages 3–4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship Week 1. Add a production LangGraph engine (the user's framework choice) behind the existing `AgentEngine` contract, build an eval suite of 10–15 cases with a pass/fail runner, add a Streamlit demo UI for the Saturday show-and-tell, fix the worst failures, and package everything for `bootcamp-submit` by Fri 2026-12-04, 6 PM IST.

**Architecture:** Same three layers (`domain` / `data` / `presentation`), same SOLID rules.
- `LangGraphEngine` is a new `data/agents` class that receives its chat model by injection and passes the shared `AgentEngineContract`.
- Eval grading is pure domain logic: `EvalCase` entities and a `GradeExtraction` use case.
- Cases come from a domain `EvalCaseSource` ABC, implemented in `data` by a file reader.
- `presentation` adds `eval` to the CLI and wires a fresh tracker per case in `di.py`.

**Tech Stack:** Python 3.13, `openai==3.61.0`, `langgraph==1.2.24`, `langchain-core==1.8.5`, `langchain-openai==1.8.5`, `pydantic` v2, `dateparser`, `pytest`, SQLite.

**Spec:** `docs/superpowers/specs/2026-12-01-standup-copilot-week1-design.md` (§5.7 evals, §5.8 layers + SOLID). Decision record: `DECISIONS.md` § "Stage 2 — framework spikes" (LangGraph chosen; parity gaps to close).

**Builds on:** `docs/superpowers/plans/2026-12-01-standup-copilot-week1-stages-0-2.md` (all 10 tasks done; branch `week1-stages-0-2`, 168 tests green).

## Global Constraints

- **Layering, enforced by `tests/test_architecture.py`:**
  - `domain/**` imports only stdlib, `pydantic`, `dateparser`, and `domain`; no `langchain`/`langgraph`/`openai`.
  - `data/**` never imports `presentation`.
  - Only `presentation/di.py` builds concrete `data` classes.
- **SOLID strictly:**
  - Interfaces are `abc.ABC`; collaborators come in through constructor injection.
  - A new engine is a new class plus one `di.ENGINES` entry, with no edits to use cases.
  - Every `AgentEngine` passes `tests/contracts/agent_engine_contract.py`.
- **Model access:** only via SubAPI at `http://127.0.0.1:8787/v1` (key `local-dev`, `OPENAI_MODEL` default `claude`). Clients use `max_retries=0` and `timeout=150`.
- **Never send:** `temperature`, `top_p`, `max_tokens`, `max_completion_tokens`, `stop`, `seed`, or `response_format`. Never combine `tools` with `response_format`.
- **Engine contract:**
  - `max_steps` (default 12) counts **model calls**.
  - 2 failed submits → `error` starts with `"submit validation failed"`.
  - Transport/model failures → `error` starts with `"model unavailable"`. `run` never raises for these.
  - `AgentOutcome.steps` equals the model calls actually made.
- **SubAPI rejects** assistant turns with non-text content or invalid JSON arguments. Echoed tool-call arguments must be a valid JSON object (`"{}"` when unparsable).
- **No guessing:** owners and dates that aren't stated become the literal `"unknown"`. Every `source_quote` must appear in the transcript.
- **Data:** synthetic only (fictional first names, fictional product "Larkspur"). No real names, companies, or secrets. Keys stay in `.env`.
- **Live calls:**
  - Run in the FOREGROUND; background runs have hit SubAPI `504 provider_timeout`.
  - Each case takes about 10–100 s.
  - Don't re-run without a code change, and say so when you do.
- **Runtime output:** `data_store/` and `traces/` (both gitignored).
- **Eval matching (controller ruling, fills the spec's "fuzzy-match ≥ threshold" left to the builder):** a summary matches when every one of the expected item's `summary_keywords` appears in the actual summary, case-insensitive. `type`, `owner`, `due_date` and `status` each accept a single value or a list of acceptable values.

## Review Focus

1. One actual item could satisfy two expected items. Matching must be **one-to-one** (most-constrained expected item first), so a single extraction can't pass two expectations (Task 3).
2. The agent resolves or updates the **wrong** `tracker_id` → that case fails with a reason naming the ids. It must not pass because the types match (Task 3).
3. SubAPI errors mid-suite (504, connection refused) → that case is reported as `error`, distinct from `fail`, and the suite continues. The summary counts pass/fail/error separately (Task 4).
4. LangGraph echoes a malformed tool call back to SubAPI → the arguments sent must be valid JSON (`"{}"`), or SubAPI 400s the next turn (Task 2).
5. Date phrases with trailing punctuation or quotes (`"by Friday."`, `"Thursday,"`, `"'tomorrow'"`) → resolved like the bare phrase (Task 1).

---

## File Structure

```text
standup_copilot/
  domain/
    entities/      eval_case.py            # ExpectedItem, TrackerExpectation, EvalCase, CaseResult
    repositories/  eval_case_source.py     # EvalCaseSource ABC
    usecases/      grade_extraction.py     # GradeExtraction
                   run_eval_suite.py       # RunEvalSuite, SuiteResult
    rules/         dates.py                # (modify) punctuation stripping
  data/
    datasources/   chat_model.py           # make_chat_model() -> ChatOpenAI
    agents/        langgraph_engine.py     # LangGraphEngine(AgentEngine)
    repositories/  file_eval_case_source.py
  presentation/    di.py (modify), cli.py (modify: `eval` subcommand)
evals/
  cases/<id>/      transcript.txt  expected.json  [seed.json]
  results/         <timestamp>-<engine>.json   # committed evidence of the final runs
tests/
  fakes.py (modify: ScriptedChatModel)
  data/test_langgraph_engine.py  data/test_file_eval_case_source.py  data/test_chat_model.py
  domain/test_grade_extraction.py  domain/test_run_eval_suite.py  domain/test_eval_case.py
  presentation/test_cli_eval.py
```

`expected.json` schema (validated by `EvalCase`):

```json
{
  "id": "c04-blocker-resolved",
  "meeting_date": "2026-12-01",
  "tags": ["blocker-resolved", "seeded"],
  "items": [
    {"type": "blocker", "owner": "Omar", "due_date": null, "status": "resolved",
     "tracker_id": 1, "summary_keywords": ["migration"]}
  ],
  "optional_items": [
    {"type": "action", "owner": "Leo", "status": "resolved", "tracker_id": 2,
     "summary_keywords": ["time zone"]}
  ],
  "max_extra_items": 1,
  "tracker_after": {"open_ids": [3, 4, 5], "resolved_ids": [1], "row_count": 5}
}
```

---

### Task 1: Pre-Stage-3 fixes (date punctuation, hermetic CLI test, pinned deps)

**Files:**
- Modify: `standup_copilot/domain/rules/dates.py`, `tests/domain/test_dates.py`, `tests/presentation/test_cli.py`, `requirements.txt`, `.gitignore` (no change expected; verify `data_store/`, `traces/`)
- Delete: `requirements-spikes.txt`. Its pins move into `requirements.txt`; `openai-agents` is dropped because it isn't chosen.

**Interfaces:** `resolve_date(phrase: str, meeting_date: date) -> str` is unchanged.

- [ ] **Step 1: Failing tests** (meeting date `2026-12-01`), added to `test_resolve_date`'s parameters:
  - `"by Friday."` → `"2026-12-04"`
  - `"Thursday,"` → `"2026-12-03"`
  - `"'tomorrow'"` → `"2026-12-02"`
  - `"EOD!"` → `"2026-12-01"`
  - `"soon."` → `"unknown"`
  - `"  by   Friday  "` → `"2026-12-04"`
- [ ] **Step 2:** Run `.venv/bin/pytest tests/domain/test_dates.py -v`. Expected: the new cases FAIL.
- [ ] **Step 3:** Implement. Before the existing rules: strip surrounding whitespace, then quotes `'"‘’“”`, then trailing `.,;:!?`, then collapse internal whitespace.
- [ ] **Step 4:** Make `test_cli_unknown_tool_mode_exit_1` hermetic. Monkeypatch `make_openai_client` in `di` so it raises `AssertionError("network")`. The test must still pass, which proves validation runs before any client is built.
- [ ] **Step 5:** Pin deps in `requirements.txt`: `openai==3.61.0`, `pydantic>=2`, `python-dotenv`, `dateparser`, `pytest`, `langgraph==1.2.24`, `langchain-core==1.8.5`, `langchain-openai==1.8.5`. Delete `requirements-spikes.txt`. Update `spikes/` docstrings to say the spikes are kept for reference; `openai-agents` is no longer installed by `requirements.txt`.
- [ ] **Step 6:** Run `.venv/bin/pip install -r requirements.txt && .venv/bin/pytest -q`. Expected: all pass (168 + the new date cases).
- [ ] **Step 7: Commit** `fix: date phrases with punctuation; hermetic tool-mode test; pin deps`

### Task 2: Production LangGraph engine (contract + parity)

**Files:**
- Create: `standup_copilot/data/datasources/chat_model.py`, `standup_copilot/data/agents/langgraph_engine.py`, `tests/data/test_chat_model.py`, `tests/data/test_langgraph_engine.py`
- Modify: `tests/fakes.py` (add `ScriptedChatModel`), `standup_copilot/presentation/di.py`

**Interfaces:**
- Consumes:
  - `AgentEngine`, `AgentOutcome`, `AgentRequest`
  - `Toolbox.execute`, `SubmissionValidator.validate`, `SUBMIT_TOOL_NAME`
  - `to_openai_tools(toolbox, validator)`
  - `system_prompt("native", tools)`
  - `Tracer.log`
- Produces:
  - `make_chat_model(model: str | None = None) -> langchain_openai.ChatOpenAI`. Reads `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL` (default `"claude"`); sets `max_retries=0`, `timeout=150`. No sampling params.
  - `LangGraphEngine(chat_model: BaseChatModel, model: str)`, which implements `AgentEngine`. The chat model is injected; the engine never builds one.
  - `di.ENGINES["langgraph"]`: a factory `lambda model: LangGraphEngine(make_chat_model(model), model or model_name())`.
  - `tests/fakes.py::ScriptedChatModel(BaseChatModel)`:
    - built from a list of `AIMessage`s or exceptions;
    - `bind_tools` returns itself;
    - records every request's messages as OpenAI dicts via `langchain_core.messages.convert_to_openai_messages`, in `.requests: list[list[dict]]`.
- Behaviour:
  - **Start from `spikes/langgraph_engine.py`.** Keep its graph, its model-call counter for `max_steps`, submit-last ordering, `invalid_tool_calls` feedback, and the 2-attempt limit.
  - **Close the parity gaps from `DECISIONS.md`:**
    - (a) **Echo sanitising.** Append a sanitised copy of the `AIMessage` to state: valid `tool_calls` unchanged; each `invalid_tool_calls` entry becomes a tool call with `args={}` and the same id, and content becomes `""`.
    - (b) **Malformed responses.** Any exception from `invoke`, or a reply that isn't an `AIMessage`, → `error="model unavailable: <ExcType>: <msg>"`, logged `kind="error"`.
    - (c) **Non-dict args.** Arguments that don't parse to an object get the same feedback as invalid JSON.
    - (d) **Tracing.** Log each model call's last input message as an OpenAI-style dict via `convert_to_openai_messages`, not `.content` only. This also makes a nudge visible as the input of the following model call.
  - **Never raise:** graph construction and `invoke` sit inside the guard, and `steps` equals model calls made on every path.

- [ ] **Step 1: Failing tests:**
  - `TestLangGraphEngine(AgentEngineContract)`:
    - `make_engine` encodes `Call` → `AIMessage(content="", tool_calls=[{"id": f"call_{n}", "name", "args"}])`, and `Fail` → `openai.APIConnectionError`.
    - `sent_messages` returns `ScriptedChatModel.requests`.
  - `test_invalid_tool_call_is_echoed_as_empty_object`: the scripted reply has `invalid_tool_calls=[{"id":"c1","name":"search_tracker","args":"{bad","error":None}]`. In the next request, that assistant message's `tool_calls[0].function.arguments == "{}"`, and the tool result contains `"not valid JSON"`.
  - `test_invalid_submit_counts_toward_limit`: two invalid submits → `error.startswith("submit validation failed")`, `steps == 2`.
  - `test_non_aimessage_reply_is_model_unavailable`
  - `test_trace_logs_last_message_as_dict`
  - `test_make_chat_model_payload_has_no_forbidden_params`: `make_chat_model("claude")._get_request_payload([HumanMessage("x")])` contains none of the forbidden keys; `max_retries == 0`; `timeout == 150`.
  - `test_di_has_langgraph_engine`
- [ ] **Step 2:** Run `.venv/bin/pytest tests/data/test_langgraph_engine.py tests/data/test_chat_model.py -v`. Expected: FAIL (import errors).
- [ ] **Step 3:** Implement `chat_model.py`, `langgraph_engine.py`, `ScriptedChatModel`, and the `di.ENGINES` entry.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: all pass, with the contract running 3 times (raw native, raw text, langgraph) and the architecture test green.
- [ ] **Step 5: Live check (foreground):** run ex01–ex05 with `python -m standup_copilot run … --engine langgraph`. Use `--db data_store/lg-ex0N.db` (delete it first) and `--seed` where the example has one. Compare each against `expected.md`. Also run ex01 against `OPENAI_BASE_URL=http://127.0.0.1:8799/v1` → expect `error: model unavailable…`, exit 1.
- [ ] **Step 6:** Append `## 2026-12-0X — Stage 3 — LangGraph engine` to `DECISIONS.md`: the parity gaps closed, and the live 5-example results table (writes, model calls, tokens, latency).
- [ ] **Step 7: Commit** `feat(data): production LangGraph engine behind AgentEngine contract`

### Task 3: Eval domain: cases, grading

**Files:**
- Create: `standup_copilot/domain/entities/eval_case.py`, `standup_copilot/domain/usecases/grade_extraction.py`, `tests/domain/test_eval_case.py`, `tests/domain/test_grade_extraction.py`

**Interfaces:**
- Produces:
  - `ExpectedItem(BaseModel)`:
    - `type: ItemType | list[ItemType]`
    - `owner: str | list[str] | None = None` (None = any)
    - `due_date: str | None | list[str | None] = "any"` (the sentinel `"any"` skips the check)
    - `status: Status | list[Status] = "new"`
    - `tracker_id: int | None = None`, required when every allowed status is `update` or `resolved`
    - `summary_keywords: list[str] = []`
  - `TrackerExpectation(BaseModel)`: `open_ids: list[int] | None = None`, `resolved_ids: list[int] | None = None`, `row_count: int | None = None`
  - `EvalCase(BaseModel)`:
    - `id: str`, `meeting_date: date`, `tags: list[str] = []`
    - `items: list[ExpectedItem]`, `optional_items: list[ExpectedItem] = []`
    - `max_extra_items: int = 1`
    - `tracker_after: TrackerExpectation | None = None`
    - `transcript: str`, `seed: list[TrackerItem] = []`
  - `CaseResult` (dataclass):
    - `case_id: str`, `verdict: Literal["pass","fail","error"]`
    - `reasons: list[str]`, `matched: int`, `expected: int`, `extras: int`
    - `steps: int`, `tokens_in: int | None`, `tokens_out: int | None`, `latency_ms: int | None`
  - `GradeExtraction().grade(case: EvalCase, run: RunResult, tracker_items: list[TrackerItem]) -> CaseResult`:
    - `steps`, `tokens_in`, `tokens_out` and `latency_ms` come from `run.steps` and `run.trace_summary`. `RunResult` is the existing class in `domain/usecases/process_transcript.py`.
    - `run.error` → verdict `error` with reason `run.error`.
    - **Matching is one-to-one.** Process expected items with the fewest acceptable candidates first, then optional items.
    - Each unmatched required item gives a reason like `missing: blocker owner=Omar status=resolved tracker_id=1 [migration]`.
    - Unmatched actual items beyond the optional matches count as `extras`. If `extras > max_extra_items`, it's a fail with each extra summarised.
    - `tracker_after` checks: open/resolved id sets equal, and `row_count` equal. Mismatches give reasons.
    - Verdict is `pass` only when there are no reasons.

- [ ] **Step 1: Failing tests:**
  - `test_exact_match_passes`
  - `test_list_values_accept_alternatives` (owner `["Ravi","unknown"]`)
  - `test_due_date_any_skips_check`
  - `test_keywords_case_insensitive`
  - `test_one_to_one_matching`: two expected actions both matching one actual → fail with one `missing`
  - `test_most_constrained_first`: the greedy order would mis-assign without sorting; the sorted order passes
  - `test_wrong_tracker_id_fails_with_ids_in_reason`
  - `test_extras_within_tolerance_pass` / `test_extras_over_tolerance_fail`
  - `test_optional_items_absorb_extras`
  - `test_tracker_after_mismatch_fails`
  - `test_run_error_is_error_verdict`
  - `test_eval_case_requires_tracker_id_for_update_only_status`
  - `test_eval_case_rejects_unknown_fields` (`extra="forbid"`)
- [ ] **Step 2:** Run `.venv/bin/pytest tests/domain/test_grade_extraction.py tests/domain/test_eval_case.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Pure domain: no I/O, imports only domain + pydantic + stdlib.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(domain): eval case entities and one-to-one grading`

### Task 4: Eval runner: case source, suite use case, CLI

**Files:**
- Create: `standup_copilot/domain/repositories/eval_case_source.py`, `standup_copilot/domain/usecases/run_eval_suite.py`, `standup_copilot/data/repositories/file_eval_case_source.py`, `tests/domain/test_run_eval_suite.py`, `tests/data/test_file_eval_case_source.py`, `tests/presentation/test_cli_eval.py`
- Modify: `standup_copilot/presentation/di.py`, `standup_copilot/presentation/cli.py`, `.gitignore` (nothing: `evals/results/` is committed)

**Interfaces:**
- Produces:
  - `EvalCaseSource(ABC)`: `load(only: list[str] | None = None) -> list[EvalCase]`, sorted by id.
  - `FileEvalCaseSource(root: Path)`: one dir per case with `transcript.txt`, `expected.json`, and optional `seed.json` (a list of `TrackerItem`). A missing or invalid file → `ValueError` naming the case dir.
  - `SuiteResult` (dataclass): `results: list[CaseResult]`, `passed`, `failed`, `errored` (ints), `pass_rate: float` (passed / total), `engine: str`, `model: str`.
  - `RunEvalSuite(source: EvalCaseSource, make_run: Callable[[EvalCase], tuple[ProcessTranscript, TrackerReader]], grader: GradeExtraction)`:
    - `execute(engine: str, model: str, only: list[str] | None = None) -> SuiteResult`
    - For each case: `make_run(case)` builds a **fresh** tracker seeded with `case.seed`, then runs `ProcessTranscript.execute(AgentRequest(case.transcript, case.meeting_date))` and grades with `reader.all()`.
    - Any exception for one case → `CaseResult(verdict="error", reasons=[str(e)])`, and the suite continues.
  - `di.build_eval_suite(engine_name: str, model: str | None, cases_root: Path = Path("evals/cases"), work_dir: Path = Path("data_store/evals")) -> RunEvalSuite`:
    - per case: a new SQLite db at `work_dir/<engine>-<case_id>.db` (deleted first), seeded, with a `JsonlTracer`;
    - the engine comes from `ENGINES`.
  - CLI `python -m standup_copilot eval [--engine raw] [--model M] [--only id ...] [--cases evals/cases] [--out evals/results]`:
    - prints a table: `case | verdict | matched/expected | extras | steps | tokens in/out | latency | first reason`;
    - prints a summary line `pass P/N (rate) · fail F · error E · engine · model`;
    - writes the JSON `--out/<YYYYmmdd-HHMMSS>-<engine>.json` (SuiteResult + per-case reasons);
    - exits 0 if no errors, else 1. Failures alone still exit 0, because grades aren't crashes.

- [ ] **Step 1: Failing tests:**
  - `test_suite_uses_fresh_tracker_per_case`: a fake `make_run` records the calls; seeds aren't shared.
  - `test_suite_continues_after_case_exception`: the middle case raises → 3 results, `errored == 1`.
  - `test_suite_counts_and_pass_rate`
  - `test_file_source_loads_case_with_seed` (tmp_path)
  - `test_file_source_bad_json_names_case_dir`
  - `test_file_source_only_filter`
  - `test_cli_eval_prints_table_and_writes_json`: monkeypatch `di.ENGINES["raw"]` with a fake engine; tmp cases dir with 2 cases (one pass, one fail) → exit 0, JSON written, summary shows `pass 1/2`.
  - `test_cli_eval_exit_1_on_error_case`
- [ ] **Step 2:** Run the new test files. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: PASS, architecture guard green.
- [ ] **Step 5: Commit** `feat: eval runner — case source, suite use case, eval CLI`

### Task 5: Eval cases (13) + baseline run on both engines

**Files:** Create `evals/cases/c01…c13/` and `evals/results/*.json`; modify `DECISIONS.md`.

**Cases.** Meeting date `2026-12-01` unless the case needs a different weekday. Each transcript is 120–400 words, fictional names, product "Larkspur". Each `expected.json` follows the schema above, `tags` include the planted trick, and every `summary_keywords` word must appear in the transcript.

| id | Source / trick |
|---|---|
| c01 | port of ex01 (happy path) |
| c02 | port of ex02 (unclear owners → `unknown`) |
| c03 | port of ex03 (vague dates → `unknown`; "by Thursday") |
| c04 | port of ex04 (seeded blocker → `resolved` tracker 1; allow seed #2 resolved as optional) |
| c05 | port of ex05 (seeded action → `update` tracker 1, due moved; plus a risk) |
| c06 | decision vs action ambiguity ("we'll go with Postgres" = decision; "Leo will migrate" = action) |
| c07 | nothing actionable (status chatter only) → `items: []`, `max_extra_items: 0` |
| c08 | explicit dates and punctuation ("by Dec 10.", "Thursday,") |
| c09 | owner by self-reference vs third person ("I'll take it" said by Maya → owner Maya; "someone from QA" → `unknown`) |
| c10 | seeded blocker still open, mentioned again → `update` (tracker 1), not new, not resolved |
| c11 | two different blockers with similar words; only one is resolved (tests the wrong-id rule) |
| c12 | risk with a conditional ("if the vendor slips…") plus a mitigation action |
| c13 | long multi-speaker standup (≈400 words, 6+ items, one reassigned owner → `update` with new owner) |

- [ ] **Step 1:** Write c01–c13. Label each by hand from the transcript (not from a model run). Keep labels lenient where the transcript is genuinely ambiguous, using lists of acceptable values or `optional_items`.
- [ ] **Step 2:** Validate the files offline: `python -c` load all cases via `FileEvalCaseSource`. Expected: 13 loaded, no errors.
- [ ] **Step 3: Baseline (foreground, once per engine):** run `python -m standup_copilot eval --engine raw`, then `--engine langgraph`. The JSON results go to `evals/results/`.
- [ ] **Step 4:** Write `## 2026-12-0X — Stage 3 — eval baseline` in `DECISIONS.md`:
  - the per-engine pass rates;
  - a per-case verdict table for both engines;
  - the failure categories (wrong type, missed item, guessed owner/date, wrong tracker_id, extra items, run error).
- [ ] **Step 5: Commit** `feat(evals): 13 labelled cases and baseline results`

### Task 6: Demo UI (Streamlit, four tabs)

**Spec:** `docs/superpowers/specs/2026-12-01-demo-ui-design.md` (approved by the user). It supersedes the parent spec's "no UI" non-goal for this demo UI only.

**Files:**
- Create:
  - `standup_copilot/presentation/web.py`: the Streamlit page; thin, with no logic beyond wiring widgets.
  - `standup_copilot/presentation/web_helpers.py`: pure helpers.
  - `demo/day1.txt`, `demo/day2.txt`, `demo/README.md`.
  - `tests/presentation/test_web_helpers.py`, `tests/presentation/test_web_app.py`.
- Modify: `requirements.txt` (add `streamlit==1.66.1`), `tests/test_architecture.py` (forbid `streamlit` in domain and data; `web.py`/`web_helpers.py` may not import `standup_copilot.data`), `standup_copilot/presentation/di.py` (only if a builder is missing; reuse the existing ones).

**Interfaces:**
- Consumes:
  - `di.build_process_transcript(db_path, engine_name, model, trace_dir)` → `(ProcessTranscript, TrackerRepository)`
  - `di.build_list_items(db_path)` → `ListItems`
  - `di.ENGINES`
  - `di.build_eval_suite(...)`
  - `AgentRequest`, `RunResult`, `CaseResult` fields, including `trace_location`.
- Produces (`web_helpers.py`, all pure, no Streamlit import):
  - `DEMO_DB = Path("data_store/demo.db")`
  - `DEMO_DAYS = {1: (Path("demo/day1.txt"), date(2026, 12, 1)), 2: (Path("demo/day2.txt"), date(2026, 12, 2))}`
  - `run_rows(run: RunResult) -> list[dict]`: one row per extracted item, with keys `type, summary, owner, due_date, status, tracker_id`. Empty list when `run.extraction is None`.
  - `tracker_rows(items: list[TrackerItem], open_only: bool) -> list[dict]`: keys `id, type, summary, owner, due_date, state`, sorted by id.
  - `latest_results(results_dir: Path) -> dict[str, dict]`: maps engine → the parsed JSON of the newest `*-<engine>.json` by filename timestamp. Unparsable files are skipped; a missing dir gives `{}`.
  - `trace_rows(path: Path) -> list[dict]`: one row per JSONL line, with keys `step, kind, name, tokens_in, tokens_out, latency_ms, error, input, output`. A missing file or a bad line → `[]` or the bad line skipped, never an exception.
  - `reset_demo_db(db: Path = DEMO_DB) -> None`: deletes the db file and its `-wal`/`-shm` sidecars if present.
- Page behaviour, from the spec's Design section. Tab labels: `1 · Day-1 standup`, `2 · Tracker`, `3 · Day-2 standup`, `4 · Evals & trace`.
  - **Engine select:** options from `di.ENGINES`, default `langgraph`.
  - **Runs:** in-process inside `st.spinner("Running the agent… (10–100 s)")`. A `run.error` shows in `st.error`.
  - **Day 2 highlighting:** rows with status `update` or `resolved` are highlighted (any styling).
  - **Evals tab:** shows `latest_results`. "Re-run evals" sits behind a warning and runs `build_eval_suite(...).execute(...)`, then reloads.
  - **Trace:** shows the selected case's `trace_rows`.
  - **Missing demo files** → `st.warning`, never a crash.
- **Demo transcripts:** synthetic, product "Larkspur", fictional first names, 150–300 words each.
  - Day 1 must produce at least: 1 blocker, 1 action with owner + date, 1 action whose owner is never stated, 1 decision.
  - Day 2 must: resolve the day-1 blocker; repeat one day-1 action with a changed due date (→ `update`); add 1 new item.
  - `demo/README.md` lists what each day should produce, as a checklist for the presenter.

- [ ] **Step 1: Failing tests (`test_web_helpers.py`):**
  - `test_run_rows_from_extraction` and `test_run_rows_empty_on_error`
  - `test_tracker_rows_open_only_sorted`
  - `test_latest_results_picks_newest_per_engine`: `20261201-100000-raw.json`, `20261201-120000-raw.json` and `20261201-110000-langgraph.json` → `raw` is the 12:00 file.
  - `test_latest_results_skips_bad_json_and_missing_dir`
  - `test_trace_rows_parses_jsonl_and_skips_bad_lines`
  - `test_trace_rows_missing_file_empty`
  - `test_reset_demo_db_removes_sidecars` (tmp_path)
- [ ] **Step 2:** Run `.venv/bin/pip install -r requirements.txt && .venv/bin/pytest tests/presentation/test_web_helpers.py -v`. Expected: FAIL (import error).
- [ ] **Step 3:** Implement `web_helpers.py`. Run the same command. Expected: PASS.
- [ ] **Step 4: Failing app smoke test (`test_web_app.py`)** with `streamlit.testing.v1.AppTest.from_file("standup_copilot/presentation/web.py")`. Monkeypatch `di.ENGINES` with a fake engine that returns a fixed extraction (no network), and point the demo db / results dir at tmp_path through env vars or module constants.
  - `test_app_renders_four_tabs`
  - `test_day1_run_shows_items_table`
  - `test_eval_tab_shows_latest_results`
  - `test_missing_demo_file_shows_warning`
- [ ] **Step 5:** Implement `web.py`, then run `.venv/bin/pytest -q`. Expected: all pass, architecture guard included.
- [ ] **Step 6:** Write `demo/day1.txt`, `demo/day2.txt` and `demo/README.md`.
- [ ] **Step 7: Live demo check (foreground, once):**
  1. Reset the demo tracker.
  2. Run day 1, then day 2, through the helpers or the page with `--engine langgraph`.
  3. Confirm against `demo/README.md`: the blocker is resolved, the repeated action is an `update`, there are no duplicate rows.
  4. Record the result in `DECISIONS.md` (`## 2026-12-0X — Demo UI`).
  5. Start `streamlit run` headless for about 5 s to confirm it boots (`--server.headless true`), then stop it.
- [ ] **Step 8: Commit** `feat(presentation): Streamlit demo UI with day-1/day-2 demo and eval viewer`

### Task 7: Fix the worst failures, re-run, ship

**Files:** Modify `standup_copilot/data/agents/prompts.py` and/or the failing component (TDD for any code fix), `README.md`, `DECISIONS.md`. Create `notes/Riseup/Week-1-Write-up.md` and `evals/results/*.json` (the after-run).

- [ ] **Step 1:** Pick the 2 biggest failure categories from Task 5. Make **one change at a time**: a prompt edit, or a code fix with a failing unit test first.
  - Re-run only the affected cases (`--only`) on the chosen engine (`langgraph`) after each change.
  - Then re-run the full suite on both engines **once** at the end.
  - Labels may only change if they were wrong against the transcript, never to make a run pass. Record every label change with its reason.
- [ ] **Step 2:** Add a before/after table to `DECISIONS.md` (per change: cases affected, pass rate before → after, regressions).
- [ ] **Step 3: README.md:**
  - the engine table (`raw` baseline, `langgraph` default);
  - how to run the evals and read results;
  - an updated architecture sketch showing the eval path (`FileEvalCaseSource → RunEvalSuite → GradeExtraction`);
  - the latest pass rates per engine;
  - the "foreground runs" SubAPI note;
  - a "Demo" section: `.venv/bin/streamlit run standup_copilot/presentation/web.py`, the four tabs, and a pointer to `demo/README.md`. Include the UI in the architecture sketch as a second presentation entry point next to the CLI.
- [ ] **Step 4: Fresh-clone check:**
  1. `git clone` the branch to a scratch dir.
  2. `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
  3. Copy `.env` from `.env.example` with the SubAPI values.
  4. Run `.venv/bin/pytest -q` (all pass).
  5. Run one example live with `--engine langgraph` (foreground).

  Record the result in `DECISIONS.md`. Fix anything a fresh clone reveals (e.g. missing `__init__.py`, unpinned dep, path assumptions).
- [ ] **Step 5: Reflection in `DECISIONS.md`:**
  - what LangGraph made easy and what it got in the way of, compared with the raw loop;
  - what the evals caught;
  - what's left for Week 2 (retries/backoff, cost caps, loop detection, context trimming, write confirmation, prompt-injection test, 25+ cases).
- [ ] **Step 6:** Write the vault note `notes/Riseup/Week-1-Write-up.md` from `Saturday-Write-up-Template.md`'s four sections (What I tried / What worked + how checked / What I'd reuse / What I'd warn others about). Leave Name/Team/Track blank for the user. Use the evidence: pass rates, the SubAPI message-shape gotcha, the 504 foreground note, the parity lesson from the spikes.
- [ ] **Step 7:** Run `.venv/bin/pytest -q` (all pass). **Commit** `docs: week 1 ship — eval results, README, reflection, write-up`
- [ ] **Step 8: STOP. Handoff to the user:** they install `bootcamp-submit`, run `bootcamp-submit check`, fix anything red, submit the write-up form, and run `bootcamp-submit` by Fri 2026-12-04, 6 PM IST. Merging or pushing the branch is the user's decision (superpowers:finishing-a-development-branch).
