# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Start each experiment session here

Read [progress.md](progress.md) and [tasks.md](tasks.md), then the relevant
[roadmap](docs/plans/roadmap.md) steps and ADRs. The two agents described
below are the historical starting point. Follow the roadmap for new work.

This is a proof of concept. Follow [What blocks a checkpoint](tasks.md#what-blocks-a-checkpoint)
when choosing work, preparing review prompts and responding to findings.
Optimize for decisive, supported evidence delivered to the writer. Prioritize
the largest quality losses and bugs that could distort grading or comparisons.
Defer production hardening, setup parity and polish. Give each reviewer
the affected case or experiment path, the impact and a focused check.

Choose an unblocked quality task. Implement, verify and record evidence
in both tracking files. Optional work can wait. Prepare each Codex
review when ready. Wait for its PASS on dependent work and continue
independent tasks. Respect the Friday compilation decision. The
held-out cases were run once on 2026-12-18 and are spent: tune nothing
on them. Leave a next action before stopping.

## What this is

A utility-driven RAG agent (bootcamp project). The `gathering` context
holds two agents. The baseline searches the mail slice with two tools and
lets the model decide what to keep. The utility agent scores raw candidate
mail (`domain/scoring.py`) and takes what beats its reading cost. Neither
is the target design: there is no claim store and no memory between runs.
A Temporal workflow runs both on one trigger, and the page at `/` shows the
two runs live. `system` is still the example "ping" context.

New work runs on one shared pipeline over PostgreSQL with pgvector:
`gathering/application/pipeline.py` (arms A and B: B is A plus a memory
slice read before the search) and `gathering/application/controller.py`
(arms C to G: the writer's model plans the lookups in one typed call
and, from D on, decides after each lookup what to keep and what to do
next. Rules and arithmetic in `gathering/domain/control.py`, prompts in
`infrastructure/controller_adapters.py`, arm F's decision model in
`infrastructure/estimator_adapters.py`). Eval rows in
`gathering/application/evaluation.py`, the six separate grades of a run
in `gathering/domain/aspects.py`, the blind judge of a brief's claims in
`gathering/domain/judging.py`, search in
`gathering/infrastructure/postgres/`, compiled memory in
`gathering/domain/memory.py` and `gathering/application/extraction.py`,
stored as write-once snapshots (`domain/snapshots.py`,
`application/memory_store.py`, `postgres/memory_store.py`).
The two older agents do not use the database.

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
| `make agent CASE=A1` or `make agent TRIGGER="..." [GOAL= AS_OF=]` | Run one agent on one trigger. `CASE` is any of the 17 development cases. `AGENT=utility` picks the utility agent, the default is the baseline. Needs only the model (Ollama, or `LLM_MODEL=test`). Writes `runs/<run_id>/trace.json` |
| `make evals` or `make evals CASE=A1` | Run the golden set (`evals/cases.jsonl`) through one agent (`AGENT=utility` or the baseline) and print pass or fail per case. Checks are code, in `gathering/domain/grading.py`. Writes `evals/results/<timestamp>.json` |
| `make db`, then `make migrate`, `make ingest` | Start PostgreSQL 16 with pgvector on 127.0.0.1:5433 without Docker (leave it running in its own terminal), apply the schema, import the 5,532 mails and their vectors. All safe to repeat. Tests in `backend/tests/db` skip with a printed reason when it is not running |
| `make agent ARM=A CASE=A1`, `make evals ARM=A SET=all` | Run arm A of the shared pipeline. Needs `make db`. `SET` is `golden` (12 cases), `search_hard` (5) or `all` |
| `make evals ARM=B SET=all SNAPSHOT=dev-500-v7` | Run arm B: arm A plus the memory slice of a frozen snapshot. `SNAPSHOT=` holds the search to that snapshot's mail for any arm, so run arm A with it too when the two are compared. `MEMORY_TOKENS=` sets memory's share of the 2,000 evidence tokens (default 500) |
| `make evals ARM=D SET=all SNAPSHOT=dev-500-v7` | Arms C to G, the controller arms. C: a fixed plan. D: decides after each lookup. E: D plus an advice number per open lookup, from the plan's own estimates. G: the same from seeded random estimates (`ADVICE_SEED`). F: the same from `DECISION_MODEL` (`d3:9b`, Ollama System One), asked about every case first and saved under `evals/decision/`. `REPETITION=` numbers the run, `DECISION_BATCH=` uses saved answers again |
| `CONTROL=no_search` (or `keyword_only`, `vector_only`, `bare_writer`) on `make evals ARM=...` | Run an arm weakened on purpose, to check that the graders notice (`infrastructure/search_controls.py`). The first three weaken the search, `bare_writer` takes the writer's instructions away. The file records `control` and is never an arm result |
| `make evals-can-fail [CONTROL=] [SET=]` | Run arm A twice for real, as it is and weakened, print both scorecards and exit 1 when the weakened one is not lower. About 80 seconds on the golden set |
| `CHANGE=no_memory_when_nothing_planned` on `make evals ARM=C` (C to G) | Run a change under test: a plan of no lookup also keeps the memory read from the writer. Off for the arms as they are compared. The file records `change`. This one was kept: arm C with it is the final configuration. `no_citation_when_nothing_shown` (any arm) was measured and not kept. Several are joined by a comma |
| `make evals-ready` | A tick or a cross for what the arm evals need: the models in Ollama, the database, the mail, the vectors, the snapshot |
| `make evals-report [GROUP=text]` | Print every table of EVALS.md, counted again from the result files that `evals/report.json` lists. No model, no database. A new result file that EVALS.md cites goes into that manifest |
| `make compare A=evals/results/<a>.json B=evals/results/<b>.json` | Pair the runs of two arms case by case, without the model: per needed sentence whether it reached each writer and by which way, and why memory lacked it. Refused when the two were not held to the same mail. Two files of one arm are named `D@<file>`. A failed run stays in its pair |
| `make arms-check RESULTS="a.json b.json ..."` | Check, from saved runs and without the model, that several arms can be compared: same model, mail, memory slice and ceilings, every charge inside them, the plan recorded before the first search, where each arm's advice numbers come from, and for arm F that each run read the decision model's answer made for exactly its input, cutoff, memory slice, model version and repetition. Exit 1 on any problem |
| `make memory-share` | Measure, without the model, what each memory share delivers to arm B's writer on the development cases |
| `make replay TRACE=runs/<id>/trace.json` | Search and pack a saved arm run again, without the model, and compare. A run on a snapshot is replayed on that snapshot |
| `make ingest-check` | Compare stored mail and vectors with the mailbox file. Reads only. Embeds 40 mails again |
| `make reconcile RESULTS=evals/results/<file>.json [PACK=1]` | Build every row of a results file again from its saved trace, without the model, and compare. `PACK=1` then copies each trace, compressed, to `evals/traces/<run id>.json.gz`. `runs/` is git-ignored, so a clone has only these copies: every script reads a trace through `agent_cli.saved_trace`, which unpacks one when the file is gone |
| `make aspects RESULTS=evals/results/<file>.json` | Grade a saved arm run on six separate aspects (context, sources, conflicts, gaps, stop, trajectory) from its traces, without the model, and say where each needed mail was lost: search, packing, writer or the run's stop |
| `LABEL=<name>` on `reconcile`, `aspects`, `replay`, `arms-check`, `compare` | Write the report as `<file>-<name>.json`, so that an earlier report of the same run is kept. Use it whenever a saved run is graded again under changed code |
| `make early-stops` | Show on real mail that a run stopped by a ceiling earns no credit and keeps its row |
| `make judge RESULTS="a.json b.json"`, `judge-control`, `judge-repeat`, `judge-sheet`, `judge-agreement` | Ask the local model, blind to the arm, whether each claim of saved briefs is stated by the mail it cites. Numbers are compared by code. `judge-control` asks about claims made wrong on purpose, `judge-repeat` asks about every claim a second time. `judge-memory RESULTS=file` judges the memory claims shown to arm B's writers and leaves the verdicts of record alone. `judge-sheet` writes `evals/judge/labels.md` for the owner (ticks are kept), `judge-agreement` compares. Needs the model |
| `make untrusted-probe` | Ask the writer about two invented mails, one imitating the other's header lines, with and without the mark that says the lines are mail text. A measure, not a gate. Needs only the model |
| `make compile SAMPLE=100` or `PILOT=1` or `PLAN=file`, `make compile-check` | Compile mail into claims with Gemma, resumable. The full mailbox (`ALL=1`) waits for CP2 |
| `make snapshot-plan`, `snapshot-freeze`, `snapshot-check` | Choose the 500 development mails, store their compiled memory once as a snapshot, check it (sources, search held to it, slices, cutoffs). `LABEL=` names the snapshot. `snapshot-plan LABEL=new SAME_AS=old` takes the mails of an older plan for the present compiler. `snapshot-load FILE=` stores a saved copy in another database |
| `make review-sheet`, `review-status` | Write `evals/review/development.md`, the sheet the owner ticks for the 17 development cases (ticks are kept), and count the ticks |
| `make review-new [SNAPSHOT=]`, `review-split [SNAPSHOT=] [UNREVIEWED=1]` | Check new cases (every `candidates*.jsonl`), write their sheet, and split the accepted ones into development and held out by rule. `SNAPSHOT=` refuses a case naming mail outside that snapshot. `UNREVIEWED=1` splits also the cases no person has ticked, and `evals/splits.json` says how many. They print counts only: see `evals/REVIEW_PROCESS.md` |
| `make evals ARM=A SET=held_out HELD_OUT_RUN=<id> SNAPSHOT=dev-500-v7` | One step of the one held-out run. `evals/held_out_run.json` records each step before it starts. A second run id, or the same step twice, is refused. The whole protocol is `backend/scripts/held_out_protocol.sh <id>` (`--dry` tries the steps on one development case). `SET=dev_extra` is the new cases the split joined to development |
| `make index` | Embed the mailbox with `EMBED_MODEL` into `data/index/` (git-ignored). Only the page's semantic ranks use it. No agent does |
| `make temporal`, `make worker`, `make api`, `make web` | Run locally, one terminal each, in that order |

One test: `cd backend && uv run pytest tests/unit/test_ping.py::test_name`.
One gate: `cd backend && uv run lint-imports` (or `ruff check .`, `pyright`).

`make up` (Docker) ran once, on one machine. The image holds only code:
compose mounts `data/mailbox`, `evals`, `data/index` and `runs`. The
Temporal image is pinned: the UI of an older one stayed blank in Chrome.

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
  gathering/  both agents: same four layers.
              Baseline: infrastructure/agents.py (Pydantic AI), behind
              application/gathering_service.py.
              Utility: application/utility_loop.py (plain code over four
              ports), arithmetic in domain/scoring.py, its two model calls
              in infrastructure/utility_adapters.py.
              Comparison: application/comparison_service.py, workflow in
              infrastructure/temporal/, routes in interface/router.py
  api.py      composition root: builds adapters, mounts routers
  worker.py   composition root: registers workflows and activities
  agent_cli.py  composition root for `make agent`. Its `build_service`,
              `build_agent` and `build_reference_search` are how other
              code (the eval runner, the API, the worker) gets the agents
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

- **The held-out cases are spent.** `evals/held_out/` was sealed until
  the one held-out run (`ho-53e8deb`, 2026-12-18, record in
  `evals/held_out_run.json`). It is open now. Never run those 44 cases
  again as a held-out result (the runner refuses a second run id and a
  repeated step), and tune nothing on them. A change made after that
  run needs new held-out cases: write them into a sealed folder the
  same way (`evals/REVIEW_PROCESS.md`), and do not read them, grep
  them or give them to a model that tunes the arms before their run.
- **The local model does not repeat itself.** At temperature 0 with a
  fixed seed, the same input gave different plans from call to call
  (2026-12-18: 5 different plans in 6 calls for A1). A reply depends on
  the request Ollama served just before. So one run of an arm is one
  sample: compare arms over repeated runs, and never expect a rerun to
  reproduce a model's reply. `make replay` checks search and packing
  from the saved replies, which is repeatable.
- **And it repeats itself exactly when what ran before is the same.**
  Three runs of arm C, each made right after arm B, wrote the identical
  plan for all 17 cases. In another order the plans and the result
  moved (9, 9, 9 needed things became 7, 8, 8). Arm F starts after a
  model reload and repeats too. So repetitions in a fixed order are one
  sample: change the order between repetitions, and say which was used.
- **A model call gets its number of attempts from the run.** The
  ledger says how many fit (`budgets.Ledger.attempts`), and controller
  and writer both call through `infrastructure/typed_calls.py`. Do not
  give an agent its own retry count. With a scripted model, a retry
  the ledger had not approved took the writer's request in one run,
  and let another pass with seven requests under a limit of six.
- **The local model fills in what a reply format lets it.** A field it
  may leave empty stays empty, and a required one is always filled.
  The controller's reply formats (`control.PlanReply`,
  `control.DecisionReply`) are built around that: read their
  docstrings before changing a field.
- **Library versions are newer than you may expect** (Pydantic AI 2.x,
  Temporal SDK 1.37, Vite 8). Read the installed source in
  `backend/.venv/lib/python3.14/site-packages` or the current docs before
  writing integration code.
- **The utility loop runs inside a workflow.** `utility_loop.py` and
  everything it calls in `domain/` must stay deterministic: no clock, no
  random numbers, no I/O, no iteration over a set where order matters. It
  gets time from its `Clock` port. All outside work goes through its
  ports, which are activities in the workflow.
- **The scoring numbers are frozen** (`ScoringConfig`, DECISIONS.md
  2026-12-05). Do not tune them on the 12 golden cases. A change alters
  the config digest that every trace records. The guide page
  (`frontend/src/routes/guide.tsx`) repeats the numbers in plain words:
  change both together.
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
  The baseline does not do this: it runs whole inside one activity
  (`run_baseline`) and signals its steps to the workflow.
- **Route function names are the OpenAPI operation ids**, and the generated
  frontend client is named after them. Keep them unique across contexts.
- **Generated files, do not edit**: `frontend/openapi.json`,
  `frontend/src/api/`, `frontend/src/routeTree.gen.ts`. They are committed.
  Run `make generate` after changing a route or schema.
- **TypeScript is pinned to 6.0.3.** The client generator crashes on 7.
- **`.env` is optional.** `runtime/settings.py` has a default for every
  setting, and `LLM_MODEL=test` is a fake model that needs no network.
  The one exception is in the Makefile: with no `.env`, the commands
  that run an arm (`evals ARM=`, `agent ARM=`, `evals-can-fail`,
  `evals-ready`) and `ingest` default to `ollama:gemma4-e4b-8k` and
  `ollama:embeddinggemma`, because an arm on the fake model measures
  nothing.
