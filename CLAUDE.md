# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

An individual project for the Techjays "Rise Up" AI bootcamp (December 2026): a **customer support resolution agent for an online store**, written in Python. One project spans three weeks: Week 1 agentic frameworks, Week 2 harness engineering, Week 3 evals.

`HANDOFF.md` holds the full context: the playbook, deadlines, approved design and SubAPI setup. Read it before making design decisions. `DECISIONS.md` (once it exists) records dated choices and their reasons; add to it whenever a meaningful choice is made.

Design spec: `docs/superpowers/specs/2026-12-01-support-resolver-agent-design.md`. Plans: `docs/superpowers/plans/`.

## Commands

uv lives in `~/.local/bin` (add it to `PATH` if `uv` isn't found).

```bash
uv sync                                   # install
uv run pytest                             # unit tests (live tests excluded by default)
uv run pytest tests/test_tools.py::test_get_order_own -v   # one test
uv run pytest -m live                     # end-to-end through SubAPI
uv run support-resolver examples/tickets/refund-in-window.json [--approve|--deny] [--keep-db] [--loop langgraph|raw]
uv run support-resolver resume <run_id> --approve|--deny [--note "..."]   # continue a paused LangGraph run
uv run run-evals [--loop langgraph|raw] [--only <id-substring>] [--cases <dir>] [--repeat N]   # golden set through SubAPI
uv run support-resolver-trace <run_id>    # print runs/<run_id>.jsonl as a timeline
uv run support-resolver-web [--reset] [--host H] [--port P]   # local chat app on :8000, data in data/web/ (SubAPI must be running)
uv run support-resolver-db                # build data/store.db from data/fixtures/store.json
```

## Architecture (approved design)

- **One agent plus a policy engine written in code.** The model only interprets the ticket and chooses actions. Business rules (30-day refund window, $50 auto-approve limit, customer scoping) live in plain Python, and the action tools enforce them whatever the model asks for. Never move a safety rule into the prompt.
- **Tools** register themselves with the `@tool` decorator in `support_resolver/tools/registry.py`; `call_tool` validates arguments with jsonschema and never raises (errors come back as `{"error": ...}`). Every lookup goes through `owned_order()`, so another customer's order looks identical to a missing one. Act tools append to `ctx.actions`, and `agent/outcome.py:derive_outcome` turns those into the run outcome. All 11 are built. Read: `get_order`, `get_customer`, `list_orders`, `search_policy`. Check: `check_refund_eligibility`, `check_replacement_eligibility`. Act: `issue_refund`, `create_replacement`, `cancel_order`, `escalate_to_human`, `send_reply`. Approval for refunds and replacements is cumulative per order across both remedies (one remedy per item).
- **Store:** SQLite. Base data is the committed fixture `data/fixtures/store.json` (generated once by `store/generate.py` with Faker, a dev-only dependency). `store/seed.py:build_db(path, overrides)` builds a fresh database from the fixtures for every run; `uv run support-resolver-db` builds the inspectable `data/store.db` (gitignored). Dates are relative to the fixed `store.TODAY` (2026-12-01). Case files' `seed_overrides` add or replace orders, customers and prior refunds. If you change `generate.py`, regenerate with `--regenerate-fixtures` and commit the JSON; `test_generator_reproduces_committed_fixtures` guards that they match.
- **Tiered autonomy:**
  - Lookups and replies run freely.
  - Refunds or replacements of $50 or less run automatically.
  - Cancelling an order that hasn't shipped runs automatically, whatever the total; delivered orders can't be cancelled (refund route).
  - Larger refunds and replacements, cancelling a shipped order, and anything unusual return `PENDING_APPROVAL`; the tools enforce this themselves.
- **Customer scoping:** tools only return data belonging to the ticket's `from` customer.
- **Mock store:** SQLite seeded with synthetic Faker data from a fixed seed. Each eval case gets a fresh copy. No Docker, because the Friday evaluator runs the repo headless on this machine.
- **Eval layout:** golden cases are `evals/cases/*.json` (26 cases); the runner and graders are in `support_resolver/evals/` (`run_evals.py`, `graders.py`) so `run-evals` is an installed script. Results go to `runs/evals/<run_id>/` (one trace per case plus `summary.json`). The default agent is the LangGraph one (`agent/agent_langgraph.py`); `--loop raw` uses the framework-free loop with the same registry and prompt.
- **Evals** are inspired by τ-bench. Each case is a JSON file that ends with an expected database state. Grading checks:
  - The outcome, an exact match on one of: refunded, replaced, cancelled, pending_approval, escalated, replied_only, refused.
  - The database changes, where any extra write fails the case.
  - Required and forbidden tools, plus the step count.
  - The facts the reply must mention, and phrases it must not mention.

## Model access: SubAPI

During development the agent calls a local OpenAI-compatible server, SubAPI (https://github.com/arjun-techjays/subAPI, cloned to `~/subAPI`), at `http://127.0.0.1:8787/v1`. It runs requests through the Claude Code or Codex CLI subscription. **SubAPI must be running before the agent or evals run.** The agent's config comes only from `.env`: `OPENAI_BASE_URL`, `OPENAI_API_KEY` (a placeholder) and `MODEL`. Its limits affect the code:

- **Tool calling is emulated:** argument schemas aren't validated, so validate tool arguments in our code. `tools` can't be combined with `response_format`. Despite the docs, it can return several tool calls in one response, so always treat `tool_calls` as a list.
- **It's slow:** each call starts a CLI process. Use `max_retries=0` and a client timeout of about 150 s.
- **Cost:** compute it ourselves from the `usage` tokens multiplied by the list price. It uses the subscription allowance, so default to Sonnet and keep eval runs small.

## Hard requirements (checked by the Friday evaluator)

- `README.md` must work from a fresh clone: problem, setup (including "start SubAPI first"), how to run the agent, how to run the evals.
- Every run writes a step-by-step trace: model calls, tool calls, results, tokens, latency.
- Keys and config go in `.env` only. The evaluator copies `.env` into its working copy, so keep `.env.example` current.
- Data must be synthetic or public only: never real customer data, real names or secrets.
