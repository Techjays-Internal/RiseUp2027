# Change Request Agent — Week 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A working end-to-end agent that turns synthetic client call notes into a decision log and confirmed
text edits in a demo Flutter app, plus an `ask` mode, traces and a 10–15 case eval runner — submitted by 18:00 IST.

**Architecture:** Python package `agent/` with deterministic tools (log, text search/edit) behind a validated
tool dispatcher; a hand-written loop (`raw_loop/`) and a framework loop share the same tools and tracer. Models via
SubAPI (OpenAI-compatible Chat Completions, emulated tool calls). The log and the demo app live in one repo.

**Tech Stack:** Python 3.12 (uv), `openai`, `python-dotenv`, `pyyaml`, `pytest`; framework chosen at 11:30
(LangGraph or Pydantic AI); Flutter 3.47 for the demo app.

**Spec:** `docs/superpowers/specs/2026-12-04-change-request-agent-design.md`

## Global Constraints
- Python `>=3.12,<3.13` via uv. Run everything with `uv run`.
- Model endpoint from env: `OPENAI_BASE_URL` (default `http://127.0.0.1:8787/v1`), `OPENAI_API_KEY` (default
  `local-dev`), `CRA_MODEL` (default `claude`), `CRA_MAX_STEPS` (default `12`). Client: `max_retries=0`, `timeout=150`.
- Never send `temperature`, `max_tokens`, `seed`. Validate every tool argument in code.
- Keys/config only in `.env` (git-ignored) + committed `.env.example`. Code must also work with no `.env` (defaults).
- Synthetic data only; the real client's name never appears in the repo.
- `confirmed_by` is set only if the confirmer's name appears verbatim in the call notes; otherwise `null`, status `pending`.
- Writes happen only through `apply_change`, only after the Confirmer returns `True`.
- Every run writes a trace to `runs/<timestamp>-<mode>.jsonl` (git-ignored).

## Review Focus
1. Call notes with no change requests (small talk only) → zero proposals, no writes, clean "nothing to record".
2. Request for text that doesn't exist / ambiguous wording matching several keys → no edit; agent reports it as
   unresolved instead of editing the nearest key.
3. Model names a confirmer not present in the notes → stored `confirmed_by: null`, status `pending`.
4. Malformed tool arguments (missing field, wrong type, unknown key) → error message returned to the model, run continues.
5. New text containing quotes, unicode, or ARB placeholders like `{name}` → ARB stays valid JSON; dropping a
   placeholder that the old text had is refused.

---

### Task 1: Scaffold + config
**Files:** Create `pyproject.toml`, `.gitignore`, `.env.example`, `agent/__init__.py`, `agent/config.py`, `tests/test_config.py`
**Interfaces:** Produces `Settings` dataclass (`base_url, api_key, model, max_steps, app_dir: Path, log_path: Path`) and
`load_settings() -> Settings` (loads `.env` if present; `app_dir` = `demo_app`, `log_path` = `demo_app/decisions/decisions.jsonl`).
- [ ] `git init`, `uv init --package` style project with python 3.12, add deps; `.gitignore` has `.env`, `runs/`, `.venv/`.
- [ ] Test `test_defaults_without_env`: with env cleared, `load_settings().model == "claude"` and `max_steps == 12`.
- [ ] Implement; `uv run pytest -q` passes. Commit `chore: scaffold project`.

### Task 2: Demo Flutter app + seed history + call notes + README problem statement
**Files:** Create `demo_app/` (Flutter, l10n enabled), `demo_app/lib/l10n/app_en.arb`, `app_es.arb`, screens
`onboarding`, `home`, `settings`, `paywall`; `demo_app/decisions/decisions.jsonl` (seed); `data/calls/*.md`; `README.md` (problem section).
- [ ] `flutter create --platforms ios,android,web --empty demo_app` (fake wellness app "Pulse"); add `flutter_localizations`, `l10n.yaml`.
- [ ] ~15 keys incl. `onboardingTitle`, `onboardingSubtitle`, `ctaGetStarted`, `paywallHeadline`, `greetingWithName` (`Hi {name}`); 2 hard-coded strings in a screen.
- [ ] Seed log with 6 entries (Oct–Nov 2026), including `onboardingTitle` Welcome → Start your journey (D-0003 confirmed by "Priya (client PO)").
- [ ] 6 call notes (Nov 12 – Dec 3) with: plain requests, a reversal back to an old value, a named confirmer, no confirmer, small talk only, an ambiguous request.
- [ ] `flutter gen-l10n` and `flutter analyze` pass in `demo_app/`.
- [ ] README: user, task, done, why an agent, 5 example inputs + expected behaviour. Commit.

### Task 3: Decision log (`agent/ledger.py`)
**Interfaces:** Produces `Decision` dataclass (fields per spec §5.2 + `applied, applied_by, applied_at, stale_locales`);
`load(path) -> list[Decision]`; `append(path, d: Decision) -> None`; `next_id(path) -> str` (`D-0001` format);
`key_history(path, key, proposed: str | None) -> dict` with `current, entries, reverts` (id of an earlier entry whose
`old` or `new` equals `proposed`, excluding the current value, else None); `search(path, query, since=None, until=None) -> list[Decision]`.
- [ ] Tests: `test_next_id_increments`, `test_reverts_detected` (Welcome after Start your journey → `D-0003`),
  `test_no_revert_for_new_text`, `test_search_by_reason_word`, `test_append_only`.
- [ ] Implement, pass, commit.

### Task 4: Text locate + ARB edit (`agent/repo_text.py`)
**Interfaces:** `find_text(app_dir, query) -> list[dict]` (`{key|None, file, line, text, kind: "arb"|"hardcoded"}`, matches key exactly or
wording case-insensitively); `apply_arb_change(app_dir, key, new_text, decision_id) -> list[str]` (edits `app_en.arb`, sets
`@key.description` pointer, marks other locales' description "needs translation (D-xxxx)", returns stale locale codes);
raises `ValueError` if key missing or a placeholder in the old text is missing from the new text.
- [ ] Tests incl. Review Focus 2 (`test_ambiguous_wording_returns_multiple`), 5 (`test_unicode_and_quotes_roundtrip`, `test_placeholder_drop_refused`).
- [ ] Implement, pass, commit.

### Task 5: Tools, validation, confirmation gate (`agent/tools.py`)
**Interfaces:** `TOOL_SCHEMAS: list[dict]` (OpenAI format) for `find_text, key_history, search_log, propose_change, apply_change`;
`class Toolbox(settings, notes_text: str, confirmer: Callable[[dict], bool], applied_by: str)` with
`dispatch(name: str, args_json: str) -> str` (always returns a string; errors as `"ERROR: ..."`), `proposals: dict[str, dict]`, `decisions_written: list[str]`.
`propose_change(key, new_text, reason, requested_by, source_quote, confirmed_by=None)`; `apply_change(proposal_id)` calls the confirmer;
on `False` appends a `rejected` entry; on `True` edits + appends entry with `applied=True`.
Confirmers: `cli_confirmer`, `always_yes`, `always_no`.
- [ ] Tests: `test_bad_args_return_error` (RF4), `test_confirmer_not_in_notes_is_nulled` (RF3), `test_apply_requires_confirmation`,
  `test_rejected_logged`, `test_hardcoded_not_applied`.
- [ ] Implement, pass, commit.

### Task 6: Tracer (`agent/trace.py`)
**Interfaces:** `class Tracer(mode: str, runs_dir=Path("runs"))`; `model_step(model, messages_count, response, latency_s)`;
`tool_step(name, args, result, latency_s)`; `finish(outcome: str) -> dict` (summary: steps, prompt/completion tokens, latency);
`path: Path`. Each line is JSON with `ts, type, ...`; tool results truncated to 2,000 chars.
- [ ] Test `test_trace_summary_totals`. Implement, pass, commit.

### Task 7: Raw loop + prompts + CLI
**Files:** `raw_loop/loop.py`, `agent/prompts.py`, `agent/cli.py` (`cra` entry point).
**Interfaces:** `run_raw(system: str, user: str, toolbox: Toolbox, tracer: Tracer, settings) -> str`;
`cra record <notes.md> [--engine raw|fw] [--yes|--no] [--as NAME]`; `cra ask "<question>" [--engine ...]`.
Record prompt: extract each change; for each call `find_text` → `key_history` → `propose_change` → `apply_change`;
report unresolved items; never guess a confirmer. Ask prompt: only answer from `search_log`/`key_history` results, cite ids, else "No record".
- [ ] Stop at `max_steps` with outcome `max_steps`. Test with a fake OpenAI client (scripted tool calls) → `test_loop_stops_at_max_steps`, `test_loop_executes_tool_then_finishes`.
- [ ] Live smoke: `uv run cra record data/calls/<plain>.md --yes` edits the ARB + appends log; `uv run cra ask "why is the onboarding title ..."` cites D-0003. (Run on a scratch copy; `git checkout demo_app` after.)
- [ ] DECISIONS.md: dated entry "what was tedious to hand-roll". Commit.

### Task 8: Framework spike + decision (11:30 checkpoint)
- [ ] Spike LangGraph and Pydantic AI (≤ 45 min each) in `spikes/`: same Toolbox, one record run each through SubAPI.
- [ ] Write a 1-page comparison (fit with emulated tools, tracing hooks, code size, confirmation-gate fit). **User decides.**
- [ ] DECISIONS.md entry: options, trade-offs, choice (in user's words). Commit.

### Task 9: Framework rebuild
**Files:** `agent/fw_loop.py`. **Interfaces:** `run_fw(system, user, toolbox, tracer, settings) -> str` (same contract as `run_raw`); CLI `--engine fw` default.
- [ ] Same two loop tests against the framework engine where possible; live smoke as Task 7. Commit.

### Task 10: Evals
**Files:** `evals/cases/*.yaml` (12–15), `evals/run_evals.py`, `evals/results/` (git-ignored).
Case schema: `id, mode: record|ask, notes (path) | question, expect: {changes: [{key, new_text}], reverts: [ids], confirmed_by: name|null, unresolved_min: int, cites: [ids], no_record: bool}`.
Runner: copies `demo_app/` to a temp dir per case, runs with `always_yes`, checks expectations in code, prints a pass/fail table and totals, writes JSON results. `--engine`, `--model`, `--only ID`.
- [ ] Cases cover all Review Focus items + flip-flop + named/unnamed confirmer + ask cited/no-record.
- [ ] `uv run python evals/run_evals.py` runs end to end. Commit.

### Task 11: Ship (by 17:30)
- [ ] Fix worst failures from Task 10 run; record before/after.
- [ ] README: setup (Node 22 + SubAPI, uv, `cp .env.example .env`), run agent, run evals, architecture sketch.
- [ ] Fresh clone check: `git clone . /tmp/x && cd /tmp/x && uv run pytest -q && uv run python evals/run_evals.py --only <one>`.
- [ ] DECISIONS.md reflection. Draft Saturday write-up (template sections). Commit; run `bootcamp-submit` (pending install steps from Arjun).
