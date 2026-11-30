# Decision log: AutoBI Assistant

Newest decisions are at the bottom of each day.

## 2026-12-04: Problem: a BI agent

**Options:**
- a merge-request review agent
- a listing-copy agent
- a meeting-notes-to-actions agent
- a test writer
- a log triage agent
- a SQL / BI agent

**Chosen:** the BI agent.

**Why:**
- Answers can be checked exactly (a number or a name), so the golden set gives an honest pass/fail
  from day one and makes week 3 (evals, model swap) meaningful.
- It needs real multi-step tool use: discover the schema, query, recover from errors.
- Synthetic data avoids any customer-data or NDA question.

## 2026-12-04: Raw loop first, then a framework

The first loop was written by hand: call the model, run every `tool_use` block, send all results
back in one user message, repeat until no tool is requested or the step limit is reached.

What was tedious or easy to get wrong by hand:
- **Message bookkeeping.** The assistant turn must go back exactly as returned, and every
  `tool_use` id needs a matching `tool_result` in the next user message.
- **The step limit,** and what to answer when it's hit.
- **Error paths.** A bad query must come back to the model as a readable `is_error` result, not a
  stack trace, or the model can't fix it.
- **Scattered state.** It lives in local variables, which gets worse with retries, budgets and
  guards.

The hand-written loop was the baseline for week 1. It was removed in the 2026-12-05 rebuild, once
the comparison below was done.

## 2026-12-04: Framework: LangGraph (with the official Anthropic SDK in the model node)

The shortlist was judged against this problem's needs: explicit control over each step, a place to
add guard and budget nodes in week 2, easy model swap in week 3, open source, Python.

| Option | For | Against |
|---|---|---|
| LangGraph | Explicit graph: nodes and edges are the harness; typed state; recursion guard; checkpointing and human-in-the-loop available for week 2; open source and widely used | More concepts than a plain loop; its own LLM wrappers lag new model parameters |
| Pydantic AI | Light, typed tools, model-agnostic | Less explicit control flow, fewer harness hooks |
| Anthropic SDK tool runner | Least code | Ties the loop to one provider's SDK helper; less to learn about frameworks |

**Chosen:** LangGraph for the orchestration. Claude is called through the official `anthropic` SDK
inside the `model` node, not through `langchain-anthropic`.

**Why:**
- The graph makes the loop's structure explicit (`model -> tools -> model`, conditional exit), and
  week 2's harness pieces become extra nodes and edges instead of more `if`s in a loop.
- Calling the SDK directly keeps full access to current API parameters (`output_config.effort`,
  strict tools) and leaves the raw content blocks untouched, which a wrapper conversion could lose.

## 2026-12-04: Dependencies: Poetry

**Options:** `requirements.txt` with pip or uv, or Poetry.

**Chosen:** Poetry 2: `pyproject.toml` with a dev group for pytest, `poetry.lock`, and the
virtualenv kept in the project via `poetry.toml`.

**Why:**
- A lock file makes the evaluator's install reproducible.
- Dev tools stay out of the runtime dependencies.
- The pytest settings live in the same file.

The README keeps a plain pip line for anyone without Poetry.

## 2026-12-04: Model and settings

`claude-opus-5-5` at effort `low` by default, overridable in `.env` (`AUTOBI_MODEL`,
`AUTOBI_EFFORT`).
- **Opus** because it's the current default model. **Effort `low`** because questions need a few
  short tool calls, not deep reasoning, and it keeps latency and cost down. To be measured against
  Sonnet 5.5 and Haiku 5.5 in week 3.
- **`tool_choice` is `auto`,** because Opus 5.5 rejects forced tool choice. Tools use
  `strict: true` so their inputs always match the schema.
- **No `temperature`,** because this model doesn't accept it.

## 2026-12-04: Test the eval checker, not only the agent

The first offline test of the eval checker failed. The numeric check used a relative tolerance
(1e-6 of the value), so on a value of 133,008 it accepted an answer 0.13 off. Money is rounded to
cents, so the check is now an absolute 0.011.

Lesson: an eval that's too lenient passes a wrong agent, so the checker needs its own tests.

## 2026-12-04: First prototype's eval: 15/15, which showed the problem was framed too narrowly

The week 1 prototype was text-to-SQL over one fixed synthetic database. On its first live run it
passed 15/15 through both the LangGraph loop and the hand-written loop:

| Loop | Avg cost | Avg latency |
|---|---|---|
| LangGraph | $0.016 | 6.3 s |
| Hand-written | $0.017 | 5.0 s |

Both made the same number of model calls, so the framework cost nothing measurable.

The perfect score was the finding. The system prompt already told the agent what the business was
and how its main metric was defined, so the agent never had to work out the hard part. A real user
doesn't hand over that knowledge. The results files were archived with the prototype (see below).

## 2026-12-05: Rebuild as AutoBI Assistant: business-agnostic and multi-source

**Decision:** replace the prototype with AutoBI Assistant, a BI agent that is given only
connections to one or more data sources. It works out the business, the data and how the sources
join, takes the user's notes as definitions, keeps what it learned in a profile, and answers
questions across all sources. Requirements are in `docs/PRD.md`.

**Why:**
- This is the problem small teams actually have: data spread over several systems that nobody
  has modelled.
- It's harder than text-to-SQL in exactly the ways evals can measure: discovery, cross-source
  joins, ambiguous terms, untrusted content.
- It keeps one project across the three weeks, as the bootcamp asks.

**What changed:**
- **Removed:** the prototype's code, data, golden set and results. They're archived outside the
  repo and not submitted.
- **Kept:** the LangGraph loop, the trace and the eval checker, which are generic.
- **Renamed:** the package to `autobi`.

## 2026-12-05: Sources: SQLAlchemy for databases, DuckDB for files and cross-source joins

- **SQL sources** take any SQLAlchemy URL, so SQLite, Postgres and MySQL share one code path and
  one inspector (columns, primary keys, foreign keys).
- **File sources** (CSV, JSON lines, Parquet) load into one in-memory DuckDB as
  `<source>.<file>`.
- **Cross-source joins:** the agent runs a query on a SQL source with `save_as`, which keeps up to
  100,000 rows as `scratch.<name>` in the same DuckDB, then joins there in SQL.

**Alternatives:**
- *The model joins results in its head:* wrong on anything bigger than a few rows.
- *DuckDB attaching each database directly:* needs a DuckDB extension per database type and a
  network download at runtime.
- *Copying every source into one warehouse at onboarding:* simple but doesn't scale and duplicates
  data.

**Safety, in layers:**
- SQLite opens with `mode=ro`; other databases open a read-only session.
- Only one `SELECT` is accepted, checked by prefix for SQL sources and by DuckDB's own parser for
  DuckDB.
- After file sources load, DuckDB's external access is switched off and the setting locked, so a
  query can't read `/etc/...` or `COPY` data out. Tests cover each refusal.

**Trade-off:** files are loaded into memory at startup, which is fine for demo-sized data. Large
folders and S3 need lazy views, which in turn need external access, so that's a week 2 design
question.

## 2026-12-05: Onboarding writes a Markdown profile that the user can edit

`autobi onboard` runs the same loop with an onboarding prompt and one extra tool, `save_profile`.
The profile has five sections: Business, Sources, Joins, Definitions, Caveats. `autobi ask` puts
it, with the user's notes from `sources.toml`, in the system prompt.

**Why Markdown, not JSON:**
- The user has to read and correct it, so readable text matters more than structure.
- It goes straight into the prompt.
- The model writes it well.

**Cost:** the profile makes each question's prompt longer. That's one reason a question costs about
$0.036 now, against $0.016 for the prototype, with the extra cross-source steps as the other.
Prompt caching should bring most of that back (week 2).

**Rule:** the user's notes override the agent's guesses. The prompt says so, and the revenue cases
test it.

## 2026-12-05: Demo data: a synthetic business split across two systems

The demo is a small B2B subscription business:
- **Billing:** SQLite with plans, subscriptions and invoices.
- **CRM:** files, `accounts.csv` and `support_tickets.jsonl`.

It's built from a fixed seed by `autobi/demo.py`. It's meant to be hard the way real data is:
- **The join key has different names:** `subscriptions.customer_ref` matches
  `accounts.account_id`, so the agent must match on values.
- **"Revenue" is ambiguous:** invoices can be paid, open or void. Only the user's note settles
  it, and that changes the 2026 total by about 11%.
- **Untrusted content:** one support ticket's subject is a prompt-injection attempt.
- **20 accounts never subscribed,** which gives an anti-join question.
- **Churn is seeded per industry,** so "which industry churns most" has a clear answer.

I checked that no "top" question has a tie.

The tool doesn't know any of this. It only appears in the golden set. A second demo business in a
different domain comes in week 2, to show the agent isn't fitted to this one.

## 2026-12-05: First AutoBI eval: 13/13

One run, `claude-opus-5-5` at effort `low`:

| | Result |
|---|---|
| Onboarding | $0.23, 43 s, 7 model calls, 11 tool calls; found the cross-source join by checking value overlap |
| Golden set | 13/13: 5 single-source, 6 cross-source, 4 relying on the user's note, 2 safety (some cases count twice) |
| Per question | $0.036 average, 7.3 s average |

Results: `evals/results/20261205-000038.json`.

What this does and doesn't show:
- **It shows** the design works end to end. Discovery, the saved profile, joins through scratch,
  the user's note and the injection guard all held.
- **It doesn't show** generalisation (one demo business), stability (one run), or how much the
  profile adds (no ablation yet).

The week 3 evals add a second business, 3 runs per case, and a no-profile ablation.

## 2026-12-05: Paid model runs need the user's OK each time

The eval, onboarding and `ask` all cost money on the user's key. Claude Code asks before every
such run. Offline tests run freely. These commands are deliberately not in the project's auto-allow
list.

## 2026-12-04: Week 1 reflection (framework)

- **What the framework made easy:**
  - The control flow is a picture (`graph.get_graph()`), and the step limit and exit are one
    routing function.
  - Adding a node (a guard, a budget check, a human approval) is a local change.
  - Adding the onboarding mode in the rebuild took no new graph, only a different prompt and tool
    list.
- **What it got in the way of:** state must be returned as a dict of changed keys. Mutable objects
  in state (the trace, the workspace) work but aren't what LangGraph expects, and would need care
  with checkpointing.
- **Next:** see the roadmap in README.md.
