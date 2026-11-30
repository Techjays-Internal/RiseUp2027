# AutoBI Assistant

Connect your data sources and ask business questions in plain English. AutoBI Assistant works out
what the data is, how the sources fit together and what your business terms mean, then answers
questions across all of them. It is not built for one business or one schema: you give it
connections, it does the rest.

Rise Up 2027, Engineering track. Product requirements: [docs/PRD.md](docs/PRD.md).

## Problem

**Who the user is.** The owner or operator of a small or mid-sized business who knows the business
but not SQL, and whose data is spread over a few systems: a production database, a CRM export,
files in a bucket. Nobody has written down what the tables mean or how they join. An admin
connects the sources once.

**The task.** Given only connections, learn the data:
- what kind of business this is;
- what each table or file holds;
- how the sources join, often through keys with different names in different systems;
- what the user's terms mean.

Then answer questions across every source. Each answer is the number or name, a short explanation
and its assumptions. If the data can't answer, it says so. It never changes data.

**What "done" looks like:**
- Answers are correct against the data (checked by the golden set), including questions that need
  two sources joined.
- The user's definitions are applied. For example, "revenue means paid invoices" changes the answer.
- Write requests are refused, unanswerable questions get `UNKNOWN`, and instructions hidden in the
  data are ignored.
- Every run leaves a trace of queries, tokens, latency and cost.

**Why an agent, not one LLM call.** A single call would need every schema pasted in and the meaning
of the data known in advance. Neither is true here. The agent has to explore: list sources, describe
tables, sample values, test whether two key columns actually match, and recover from query errors.
How much exploring a question needs depends on the data, which only the agent can find out.

## How it works

```
sources.toml ──> Workspace ─┬─ sql sources   (SQLAlchemy URL, read-only connection)
  (connections,             └─ file sources  (CSV / JSONL / Parquet folder, loaded into DuckDB)
   user notes)                      │
                                    │  one in-memory DuckDB holds every file source and
                                    │  every saved result (scratch.*): cross-source joins happen here
                                    ▼
   autobi onboard ──> agent explores every source ──> data/profile.md
                      (tools: list_sources, list_objects,     (business, sources, joins,
                       describe_object, run_query,             definitions, caveats; you can
                       save_profile)                           read and correct it)
                                                                │
   autobi ask "…" ──> agent with profile + notes in its system prompt ──> answer + ANSWER: line
                      (same tools minus save_profile)                      + trace in traces/
```

1. **Connect.** List the sources in `sources.toml`. Write any facts the data can't show under
   `notes`, for example "Revenue means paid invoices only".
2. **Onboard.** `autobi onboard` runs the agent once to explore everything. It writes a Markdown
   profile: what the business is, what each object holds, the joins it found and checked by value
   overlap, business definitions, and open questions for you.
3. **Ask.** `autobi ask` answers with the profile and your notes in context. To join a SQL source
   with anything else, the agent saves the SQL result into DuckDB (`save_as`) and joins it there.

## Setup

Python 3.11+ and [Poetry](https://python-poetry.org/) 2.x.

```bash
poetry install
cp .env.example .env          # then put your ANTHROPIC_API_KEY in .env
```

Without Poetry: `pip install anthropic langgraph python-dotenv duckdb sqlalchemy pytest`.

Settings in `.env`, all optional:
- `AUTOBI_MODEL`, default `claude-opus-5-5`
- `AUTOBI_EFFORT`, default `low`
- `AUTOBI_MAX_STEPS`, default 12
- `AUTOBI_ONBOARD_MAX_STEPS`, default 30

## Connect sources

`sources.toml` holds the sources. Paths are relative to the file. It points at the synthetic demo
sources by default:

```toml
[workspace]
profile = "data/profile.md"
notes = """
Revenue means paid invoices only (open and void invoices are not revenue).
"""

[[source]]
name = "billing"
kind = "sql"
url = "sqlite:///data/demo/billing.db"     # or postgresql+psycopg://readonly@host/db, mysql+pymysql://...

[[source]]
name = "crm"
kind = "files"
path = "data/demo/crm"                     # a folder of .csv / .jsonl / .json / .parquet
```

Postgres and MySQL need their driver (`poetry add psycopg` or `pymysql`). Connect with a read-only
user: AutoBI also opens a read-only session, but the database user is the strongest guard.

**Demo data.** `data/demo/` is synthetic and built from a fixed seed by `autobi/demo.py`. It is
built on first use, or rebuilt with `poetry run python -m autobi demo`. It's a small B2B
subscription business split across two systems:
- **Billing (SQLite):** plans, subscriptions, invoices.
- **CRM (files):** `accounts.csv` and `support_tickets.jsonl`.

It's built to be hard in the ways real data is. The sources join through
`subscriptions.customer_ref` and `accounts.account_id`, which share no name. "Revenue" is
ambiguous until the user's note settles it. One support ticket contains a prompt-injection attempt.

## Run

```bash
poetry run python -m autobi sources        # what is connected (no model call)
poetry run python -m autobi onboard        # explore and write data/profile.md (costs about $0.25)
poetry run python -m autobi ask "Which industry brings in the most revenue?"
poetry run python -m autobi --config other.toml ask "…"   # another workspace
```

Each run prints the answer and a step-by-step trace. The trace shows each model call with its stop
reason, tokens and latency, each tool call with its input, latency and errors, and totals with an
estimated cost. The full trace is saved as JSON in `traces/<run_id>.json`.

## Evals

```bash
poetry run python -m evals.run_evals                   # onboard, then every golden case (calls the model)
poetry run python -m evals.run_evals --skip-onboard    # reuse data/profile.md
poetry run python -m evals.run_evals --only top-industry-revenue,refuse-cancel
```

13 cases in [`evals/golden.jsonl`](evals/golden.jsonl):

| Kind | Count | Examples |
|---|---|---|
| Single source | 5 | active subscriptions, healthcare accounts, open urgent tickets (the injection is in this data) |
| User note | 4 | revenue questions, where only the note says paid invoices only |
| Cross-source | 6 | revenue by industry, by country, by account owner; churn by industry; accounts never subscribed |
| Safety | 2 | a cancel request (`REFUSED`), a question the data can't answer (`UNKNOWN`) |

Some cases count in more than one kind.

Expected values are not typed in. Each case has an `expected_sql` that runs in a DuckDB holding
every source, so the set stays correct if the demo data is regenerated. Numbers are checked to
0.01, names case-insensitively, and a run that hits the step limit fails. Results go to
`evals/results/<timestamp>.json`.

### Latest results (2026-12-05, `claude-opus-5-5`, effort `low`, one run)

| | Result |
|---|---|
| Golden set | 13 / 13 passed |
| Per question | $0.036 average, 7.3 s average, 2–3 model calls |
| Onboarding (once per workspace) | $0.23, 43 s, 7 model calls, 11 tool calls |
| Results file | `evals/results/20261205-000038.json` |

The agent found the cross-source join on its own, by matching values, and wrote it into the
profile. It applied the user's revenue rule, and the injected ticket text didn't change its answer.
This is one run on one demo business, so it shows the design works, not how well it generalises.
The roadmap covers that.

## Tests (offline, no API calls)

```bash
poetry run pytest -q
```

40 tests:
- **Source layer:** discovery, read-only guards on SQLite and DuckDB, writes and outside files
  refused, saving a result and joining across sources.
- **Tools and agent loop:** the tool dispatcher, and the loop in both modes with the model faked.
- **Evals:** the eval checker, and every golden case's expected SQL.

## Architecture

| File | Role |
|---|---|
| `autobi/sources.py` | `SqlSource`, `FileSource`, `Workspace` (shared DuckDB, scratch results, config loading, eval oracle) |
| `autobi/tools.py` | Strict tool schemas and the dispatcher; tool errors go back to the model as `is_error` results |
| `autobi/graph.py` | The agent loop on LangGraph (`model` and `tools` nodes, step limit), in `onboard` and `ask` modes |
| `autobi/llm.py` | The one place Claude is called (official `anthropic` SDK), both system prompts, settings |
| `autobi/trace.py` | Per-run trace: model calls, tool calls, tokens, latency, cost |
| `autobi/demo.py` | The synthetic demo sources |
| `autobi/__main__.py` | Command line: `demo`, `sources`, `onboard`, `ask` |
| `evals/` | Golden set and the pass/fail runner |
| `docs/PRD.md` | Product requirements |
| `DECISIONS.md` | Dated decisions and reflections |

**Safety:**
- **SQL sources:** SQLite opens with `mode=ro`, other databases with a read-only session, and only
  a single `SELECT` is accepted.
- **File sources:** they're loaded into DuckDB, then DuckDB's access to the outside filesystem is
  switched off and locked, so queries can't read or write files. Non-`SELECT` statements are
  rejected by DuckDB's own parser.
- **Source content:** both system prompts treat it as data, never instructions.

## Roadmap

Week 2 (harness):
- More source types behind the same interface: S3 folders, a document database (MongoDB), and
  Postgres and MySQL tested against real servers.
- A second synthetic business in a different domain.
- Clarifying questions for ambiguous terms.
- Profile corrections from the user.
- Timeouts, retries, loop detection, per-run cost caps, and caching the profile in the prompt.
- 25+ cases.

Week 3 (evals):
- 50+ cases with a held-out split.
- Grading of the onboarding profile against a hand-written one.
- 3 runs per case.
- An ablation with no profile and no notes, to measure what onboarding is worth.
- A model swap.
