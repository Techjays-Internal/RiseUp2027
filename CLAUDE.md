# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A utility-driven RAG agent (bootcamp project). Week 1 holds the baseline
agent in the `gathering` context: it searches the mail slice with two tools
and returns an evidence brief and a step trace. It is not the target
design: nothing is scored by utility yet. `system` is still the example
"ping" context. There is no database.

- `backend/`: Python 3.14, FastAPI, Pydantic AI, Temporal, managed by uv.
- `frontend/`: React, TanStack Router and Query, Vite, managed by pnpm.
- `README.md`: the problem statement, setup and how to run. `DECISIONS.md`:
  why things are the way they are. Add a dated entry there when you make a
  structural choice.
- `docs/problem/`: the problem framing, one idea per page. Read
  `01-overview.md` before designing the agent. It frames two linked
  problems: representing stored records as claims, and gathering by utility.
- `data/mailbox/`: the Enron mail slice the agent will search, plus an
  answer key of real cases. `SLICE.md` there explains it. A test fails if
  the slice changes without the answer key being checked again.

## Commands

Run from the repo root. The frontend needs Node 24: either
`cd frontend && fnm use` first, or prefix with `fnm exec --using=24 --`.

| Command | What it does |
|---|---|
| `make install` | `uv sync` and `pnpm install` |
| `make check` | Every gate, in order: ruff format check, ruff lint, pyright, import-linter, pytest, then regenerate the API client, Biome, `tsc`, `vite build` |
| `make format` | Auto-fix formatting and lint on both sides |
| `make test` | Backend tests only |
| `make generate` | Re-export `frontend/openapi.json` and regenerate `frontend/src/api` |
| `make data` | Rebuild `data/mailbox/messages.jsonl` from `data/raw/` (after `make data-raw`, a 443 MB download). Not needed for normal work: the slice is part of the repo |
| `make agent CASE=A1` or `make agent TRIGGER="..." [GOAL= AS_OF=]` | Run the baseline agent on one trigger. Needs only the model (Ollama, or `LLM_MODEL=test`). Writes `runs/<run_id>/trace.json` |
| `make evals` or `make evals CASE=A1` | Run the golden set (`evals/cases.jsonl`) through the agent and print pass or fail per case. Checks are code, in `gathering/domain/grading.py`. Writes `evals/results/<timestamp>.json` |
| `make temporal`, `make worker`, `make api`, `make web` | Run locally, one terminal each, in that order |

One test: `cd backend && uv run pytest tests/unit/test_ping.py::test_name`.
One gate: `cd backend && uv run lint-imports` (or `ruff check .`, `pyright`).

`make up` (Docker) exists but has never been run: Docker was not reachable
when the scaffold was written.

## Backend layout

```
backend/src/utility_driven_rag_agent/
  shared/     pure code any context may use: errors.py, llm.py (ChatModel port)
  runtime/    plumbing: settings, tracing, Temporal client, ChatModel adapter
  system/     EXAMPLE context: copy it for a real one, then delete it
    domain/          pure Pydantic models and rules
    application/     use cases, and the ports (Protocols) they need
    infrastructure/  adapters that implement those ports (Temporal here)
    interface/       HTTP routes and request/response schemas
  gathering/  the baseline agent: same four layers. The Pydantic AI agent
              is infrastructure/agents.py, the use case is
              application/gathering_service.py
  api.py      composition root: builds adapters, mounts routers
  worker.py   composition root: registers workflows and activities
  agent_cli.py  composition root for `make agent`. `build_service(config)`
              is how other code (the eval runner) gets the agent
```

A request flows: `interface/router.py` -> `application/ping_service.py` ->
`PingRunner` port -> `infrastructure/temporal/runner.py` -> workflow ->
activity (`PingActivities`) -> `domain/ping.py`.

## Rules that `make check` enforces

1. **Layers** (import-linter). Inside a context, `interface` and
   `infrastructure` may import `application` and `domain`, but not each
   other. `application` may import `domain`. Never the other way. A context
   holds nothing but these four layer packages.
2. **Pure core** (import-linter). `shared`, `domain` and `application` may
   not import `fastapi`, `temporalio`, `pydantic_ai`, `logfire` or our own
   `runtime`, not even indirectly. They get what they need passed in.
3. **Wiring** (import-linter). Only `api.py` and `worker.py` connect
   adapters to use cases. Nothing imports those two files. `shared` and
   `runtime` never import a context.
4. **Import modules, not names** (`tests/architecture`). Write
   `import fastapi` and `fastapi.APIRouter()`, or
   `from temporalio import workflow`. Never `from fastapi import APIRouter`.
   Only `typing`, `collections.abc` and `typing_extensions` are exempt.
5. **Google style** (ruff). 80 columns, Google docstrings on everything
   public, one import per line, no relative imports. Tests need no
   docstrings.
6. **Types** (pyright). Strict in `shared`, `domain` and `application`.
   Standard elsewhere.

## Adding a bounded context

1. Copy `system/` to `<name>/` with the same four layer folders.
2. In `backend/pyproject.toml`, add `utility_driven_rag_agent.<name>` to the
   three lists marked "every context". A test in `tests/architecture` fails
   until you do. With a second context, also add an import-linter
   `independence` contract between the contexts.
3. Give the router a `build_router(service)` factory. Mount it in
   `api.build_app`, and build its real adapters in `api.create_app`.
4. Write activities as methods of a class that takes its dependencies in
   `__init__` (see `PingActivities`). Register them and the workflows in
   `worker.build_worker`, and build the class in `worker.run`.
5. Put tests in `backend/tests/{unit,temporal,api}`. Test use cases with a
   hand-written fake of the port, as `test_ping_service.py` does.
6. Run `make check`. It regenerates the frontend client from the new routes.

## Things that are easy to get wrong here

- **Library versions are newer than you may expect** (Pydantic AI 2.x,
  Temporal SDK 1.37, Vite 8). Read the installed source in
  `backend/.venv/lib/python3.14/site-packages` or the current docs before
  writing integration code.
- **Workflow files** are re-imported in a sandbox for every run. Import our
  own modules inside `with workflow.unsafe.imports_passed_through():` and
  keep the file free of side effects. See `workflows.py`.
- **Temporal plugins go on the client only** (`runtime/temporal_client.py`).
  Workers inherit them. Do not set a data converter by hand.
- **Bound every run.** Temporal retries a failing activity forever and
  lets a workflow run forever unless told otherwise. Give each activity a
  `retry_policy` with `maximum_attempts` (see `workflows.py`) and each
  workflow an `execution_timeout` (see `runner.py`).
- **The API and the worker are separate processes.** No shared in-memory
  state. Data moves through workflow inputs and results.
- **`ChatModel` is for direct model calls only.** A durable Pydantic AI
  agent goes in `<context>/infrastructure/agents.py` as
  `Agent(model, name=..., capabilities=[TemporalDurability()])`, behind its
  own port. `TemporalAgent` is deprecated. Never put clients or
  repositories in agent `deps`: they are copied into Temporal history.
- **Route function names are the OpenAPI operation ids**, and the generated
  frontend client is named after them. Keep them unique across contexts.
- **Generated files, do not edit**: `frontend/openapi.json`,
  `frontend/src/api/`, `frontend/src/routeTree.gen.ts`. They are committed.
  Run `make generate` after changing a route or schema.
- **TypeScript is pinned to 6.0.3.** The client generator crashes on 7.
- **`.env` is optional.** `runtime/settings.py` has a default for every
  setting, and `LLM_MODEL=test` is a fake model that needs no network.
