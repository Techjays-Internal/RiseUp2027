# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Read MEMORY.md for current state, open work and gotchas; update it at the end of a session (keep it
under 150 lines).

@MEMORY.md

## What this is

An order resolution agent for a synthetic online store (Rise Up 2027 challenge): it resolves a
customer's order problem in one chat and never gives more than the store's policy allows. It
verifies the customer, then handles returns, delivery, cancellations and billing through **skills**,
with every business rule **enforced in code inside the tools**, not just in the prompt. All data is
synthetic. Reasons for past choices are in `DECISIONS.md` (dated D1-D16); read the relevant entry before
reversing a decision. `EVALS.md` explains the evals; `CHANGELOG.md` uses Keep a Changelog.

## Environment (Windows, Smart App Control)

- Always run Python as `python -m ...` (`uv run python -m ...` or `.venv/Scripts/python.exe -m ...`).
  Console-script launchers and uv's venv launcher are blocked on this machine (DECISIONS D3); that is
  why `scripts/setup.ps1` creates the venv with Python's own `venv` module. `uuid-utils<0.20` is
  pinned for the same reason.
- LLM calls go to **SubAPI** (`../subAPI`, `npm start`, `http://127.0.0.1:8787/v1`), an
  OpenAI-compatible gateway over the Claude Code CLI. No API keys. It can't set `temperature`, tool
  calling is emulated (tool args are validated by Pydantic in our registry, not by SubAPI), and each
  call takes 4-6 s. Live runs vary; re-run a failure before treating it as a pattern.
- Settings come only from `.env` (`.env.example` lists all): `AGENT_MODEL`, `MAX_STEPS`,
  `STORE_TODAY` (fixed date so policy windows are reproducible), `DB_PATH`, `CHECKPOINT_DB`,
  `CONFIRM_IN_CODE`, `AGENT_MODE` (`case` default, or `skills`).

## Commands

```powershell
uv run python -m pytest -q                              # backend unit tests, offline (fake LLM)
uv run python -m pytest tests/test_tools.py::test_p3_write_needs_a_later_turn -q   # one test
uv run python -m evals.run                              # all live eval cases (needs SubAPI, ~10 min)
uv run python -m evals.run --set D C --case W1-11       # sets (ID prefix) and cases add up
uv run python -m support_agent seed                     # rebuild data/store.db (resets all actions)
uv run python -m support_agent chat | ask "msg" | serve | health | raw "msg"
cd web; npm test; npx tsc --noEmit; npm run build       # UI tests, typecheck, build (served by `serve`)
cd web; npm run gen:types                               # regenerate src/api/schema.d.ts (API must be running on :8765)
```

There is no linter configured.

## Architecture

**Two agent modes** (`AGENT_MODE`, DECISIONS D15). **Case mode** (default): fixed prompt
(`prompts.case_prompt`) and five tools: `verify_customer`, `open_case`, `get_evidence`, `act`, `escalate`.
`case/builder.py` builds the case file for an order by calling `build(s, order)` in every
`skills/<name>/case.py` (facts, allowed `Option`s, what is not available and why); `act` rebuilds the
options and runs one through the existing skill handler. `act` is the write tool the P3 gate sees.
Contract: `docs/case-file-mode.md`. **Skills mode** is everything described below about `load_skill`.
Tests pin skills mode in `conftest.py`; case-mode tests opt in with `replace(settings, agent_mode="case")`.
An option's handler must accept what its case module offers (`tests/test_case_options.py` proves it for
every seeded order), so change a handler and its `case.py` together. The `claims` skill (D16) is the
one whose options depend on what the conversation has read: evidence rows live in the `evidence` table,
reads are logged in `evidence_views` per run id (`store/evidence.py`), and `skills/claims/policy.py`
turns rows + viewed sources into the allowed outcomes. Only orders with evidence rows (A1020-A1025) are affected.

**Agent loop** (`support_agent/agents/langgraph_agent.py`): LangGraph `agent node <-> tools node`.
On **every model call** the system prompt and the bound tools are rebuilt from the active skills:
`prompts.system_prompt()` = `BASE` (identity, facts, confirm rule, security, skill catalogue) + each
active skill's `prompt`; tools = shared tools + active skills' tools (`tools.available_tools`). The
tools node snapshots the allowed list, so a skill loaded in a batch only unlocks its tools on the next
call. Graph state (`SupportState`) carries messages plus the session fields (verified customer, failed
attempts, active skills, turn, prepared writes); the tools node writes them back and `_restore()`
reloads them, so with the SQLite checkpointer a conversation survives a restart. The thread id is the
tracer's `run_id`; the API uses the session id as both.

**Skills** (`support_agent/skills/`): each is a folder with `policy.py` (rules as code, rule IDs
match `docs/policies/<name>.md`), `tools.py` (handlers, Pydantic arg models, `ToolSpec`s) and
`__init__.py` (`SKILL = Skill(...)`). Register by adding to `_ALL` in `skills/__init__.py`; nothing
in the core changes. At most `MAX_ACTIVE = 3` are loaded. `tests/test_skill_contract.py` requires a
policy doc, an eval file with 5+ cases, valid schemas and unique tool names.

**Tools** (`support_agent/tools/`): `registry.call_tool` is the single entry point: parses args,
refuses tools outside `allowed` (naming the skill to load), validates with Pydantic, applies the
**P3 confirm gate**, runs the handler, traces the call, and never raises. Shared tools are in
`handlers.py` (`verify_customer`, `get_order`, `load_skill`, `escalate`). `guards.py` holds the
platform rules every skill must use: `owned_order` (P1 identity/ownership), `needs_approval` (P2: money
out over Rs 5,000 becomes `status=pending_approval`), `existing_resolution` (one resolution per order,
only counting `resolves=1` actions; also a unique index), `money_out` (money already sent back for an
order, so two actions never refund the same money), and `record_action`, the **only writer** of the
`actions` table (pass `conn=` to write in the caller's transaction). Policy numbers come from
`support_agent/policy_values.toml` via `policy_values.py`, never from constants.

**P3 confirm before acting** (`CONFIRM_IN_CODE`, default on): for a `ToolSpec` with `writes=True` and
`confirm=True`, the first call only prepares the action and returns `needs_confirmation`; the same
call (same args, `note` ignored) runs only in the next customer turn (`Session.turn`, incremented in
`SupportAgent.reply`; older proposals expire and a failed turn doesn't count). `escalate` opts out (`confirm=False`, rule P4). Prompts tell the agent to prepare
in the same reply as the offer; otherwise customers get asked twice (DECISIONS D13).

**Store** (`support_agent/store/`): SQLite with a versioned schema (`SCHEMA_VERSION` in
`database.py`). Bump it whenever `SCHEMA` changes: `ensure_db` rebuilds an older store. `seed.py` is
deterministic; the scenario order IDs (A1001-A1019) are referenced by eval cases and tests, so don't
change existing ones; add new IDs. Each action has an `action` plus a `status`;
`guards.resolution_label` turns them into the labels evals and the UI use (`refund_pending_approval`,
`cancel_pending_approval`, ...). `approvals.py` backs `GET/POST /api/approvals`.

**API and UI**: `support_agent/api/` is FastAPI built by `create_app(settings, agent_factory=...)`
(tests inject a fake agent). `sessions.py` keeps one agent per chat and resumes saved sessions. `web/`
is React + TanStack Router/Query; API types are generated from FastAPI's OpenAPI schema, so Pydantic
models in `api/models.py` define both sides. Restart `serve` after backend changes before
regenerating types.

**Evals** (`evals/`): every `evals/cases/*.json` file is a set (file stem = set name in results).
Cases have scripted `turns` or an LLM-played customer (`simulate`, `evals/customer.py`). Each case
gets a fresh store; grading is code only (`checks.py`: final actions for this run id, trace, replies).
Phrase checks are substring-based (`reply_safety` ignores negated phrases), so when a case fails, read
the reply before changing the agent: several past failures were the check, not the agent (EVALS.md).

**Raw loop** (`agents/raw_loop.py`) is the week 1 no-framework learning artifact with only
`verify_customer` and `get_order`; keep it working but don't extend it.

## Testing conventions

- Backend tests never call an LLM: `tests/conftest.py` provides a seeded temp store, temp checkpoint
  file, `fake_llm` (scripted `AIMessage`s via `ai(...)` / `tool_call(...)`), and patches
  `langgraph_agent.chat_model`. Simulate a restart by clearing `langgraph_agent._SAVERS`.
- Frontend tests stub `fetch` per route with `mockFetch` and render with `renderWithQuery`
  (`web/src/test/utils.tsx`).
- After a behaviour change: run pytest, then the affected eval set, then the full eval run, and record
  the result in DECISIONS.md.

## Documentation rules (from the user)

- Keep `README.md` in the layout the challenge expects. Don't add tables of test customers, customer
  names or emails, or other extra sections. Ask before adding a README section.
- No customer names or emails in `EVALS.md` or `CHANGELOG.md` either; describe cases by scenario and
  order ID.
