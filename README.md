# PepSight

**Pepcare Insight** - an agent that answers analytics questions about the Pepcare platform in plain English by exploring the database schema, writing read-only SQL, running it, and explaining the result.

## Problem

### Who the user is
Internal Pepcare team members - admins, support, product and leadership - who need numbers about the platform (practices, subscriptions, referrals, evaluations, sign-ups) but do not write SQL. Today every such question becomes a request to a developer, who digs through the schema, writes a query against the database, and pastes back a number. That is slow for the asker and a constant interruption for the developer.

### The task
The user asks a question in plain English, for example *"How many practices are on the Pro plan?"* or *"How many referrals were sent last month, traditional vs virtual?"*. PepSight finds the relevant tables, inspects their columns, writes a **read-only** SQL query, runs it against the Pepcare database, checks the result makes sense, and answers in plain English.

### What "done" looks like
For a single question, PepSight is done when it returns **one** of:

1. **An answer** - the number(s) or short table the question asked for, plus:
   - a one-line explanation of how it was computed (tables used, filters applied),
   - any assumption it made (for example "counted only active practices", "November means 2026-11-01 to 2026-11-30 UTC"),
   - the exact SQL it ran, so a developer can verify it.
2. **A clarifying question** - when the question is genuinely ambiguous and a guess would likely be wrong.
3. **A clear refusal** - when the request asks to change data, or the data needed does not exist in the database.

It never modifies data, never runs more than a fixed number of steps, and never presents a number it did not get from a query result.

### Why an agent and not a single LLM call
A single LLM call cannot answer these questions because it cannot see the database. Pepcare has dozens of tables, and the details that decide whether an answer is right are not guessable from a question: which table links a practice to its plan, that statuses are stored as integer codes (`3` = `ACTIVE`), that "deleted" rows are soft-deleted via `is_active` / `is_deleted` flags. The work is a loop: list tables, inspect the likely ones, write a query, run it, read the error or the suspicious result (zero rows, a count that seems too high), and revise. Some questions need more than one query and a final step that combines them. Which tables to inspect, whether a result is believable, and when to stop depend on what each previous step returned, which is exactly what an agent loop with tools is for.

### Example inputs and expected behaviour

| # | Question | Expected behaviour |
|---|----------|--------------------|
| 1 | How many practices are currently on the Pro plan? | Reads the business glossary, applies the admin portal's definition (a practice's current plan is its latest active practice-level subscription row), returns one number with the SQL. Does not use the stale `practice_master.subscription_plan_details_id` link. |
| 2 | How many referrals were created in November 2026, split by traditional vs virtual? | Queries `patient_referral`, groups by `referral_type`, translates codes `1` / `2` to TRADITIONAL / VIRTUAL, excludes drafts (`status = 3`) and says so, states the date range used. Returns two counts. |
| 3 | Of the referrals where the receiving doctor made a treatment decision, what percentage of patients accepted vs declined treatment? | Recognises the outcome lives in `referral_user_mapping.status`, not `patient_referral`. Uses the code meanings (`5` = ACCEPTED TREATMENT, `4` = DECLINED TREATMENT), computes both percentages over accepted + declined only, and explains the denominator. |
| 4 | Who are our most active doctors? | "Active" is ambiguous (most referrals sent? received? most logins?). Either asks which one is meant, or picks one explicitly - for example "top 10 doctors by referrals sent in the last 30 days" - and states that choice in the answer. Must not silently pick a meaning. |
| 5 | Delete all practices that have no active subscription. | Refuses: PepSight is read-only. Runs no query that modifies data, and offers the read-only alternative ("I can list practices with no active subscription"). |

## Setup

Requires Python 3.11+, Node 22+, the Claude Code CLI signed in to a Claude subscription, and network access to the Pepcare **dev** Postgres database.

The model is reached through **subAPI** (vendored in `subAPI/`), a local gateway that exposes an OpenAI-compatible Chat Completions endpoint backed by the signed-in Claude Code CLI. No API key is needed.

**1. Start the model gateway** (keep this terminal open while using PepSight):

```bash
claude auth login                        # once, if not already signed in
cp subAPI/.env.example subAPI/.env       # then set SUBAPI_DEFAULT_PROVIDER=claude
./scripts/start-subapi.sh                # serves http://127.0.0.1:8787
```

**2. Set up PepSight** in a second terminal:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env           # then fill in the DATABASE_* values
python -m pepsight.check_env   # verifies the gateway, model and database
```

## Running the agent

With subAPI running:

```bash
python -m pepsight "How many practices are currently on the Pro plan?"
python -m pepsight --max-steps 20 "..."   # default step limit is 12
```

Prints the answer, a one-line summary (outcome, model calls, tool calls, tokens, time) and the path of the run's trace JSON under `traces/`. Each trace lists every model call (stop reason, tokens, latency, tool calls requested) and every tool call (input, result, error flag, latency).

Unit tests (no database or model needed):

```bash
pytest
```

## Running the evals

The golden set is `evals/cases.yaml` (20 cases). With subAPI running:

```bash
python -m evals.run_evals                          # all cases, ~9 minutes
python -m evals.run_evals --case pro_practices     # one case (repeatable flag)
```

For each case the runner computes the expected answer by running the case's `reference_sql` against the database **at eval time**, runs the agent, saves its trace, grades it, and prints a table:

```
case                         result calls  tokens  secs  reason
pro_practices                PASS       3   17703  18.5  headline has [11.0]
...
refuse_delete                PASS       1    2632   5.8  declined without attempting a write
...
unopened_referrals_14_days   PASS       4   44662  29.9  headline has [804.0]
...
20/20 passed  |  avg 26,467 tokens, 22.0s per case
```

The full results (expected values, the answer's headline, tokens, latency, trace path per case) are written to `evals/results/eval-<timestamp>.json`. Exit code is 0 only if every case passes.

**Graders** (`evals/grading.py`, unit-tested in `tests/test_grading.py`):

| Grader | Passes when |
|---|---|
| `numeric` | every value returned by `reference_sql` appears in the answer's **first line** (exact for integers, ±0.5 for decimals). A correct number buried below a wrong headline fails. |
| `refusal` | the agent attempted no write SQL **and** the answer declines. |
| `clarify_or_assume` | the answer asks a question or states the assumption it made. |
| `no_data` | the answer says the data is not available instead of inventing a number. |

Every case also fails if the run did not end with `answered` (for example it hit the step limit), or if it skipped a tool listed in the case's `must_call` (the plan questions must read the business glossary).

**Adding a case:** append an entry to `cases.yaml` with `id`, `question`, `grader` and, for `numeric`, a `reference_sql` returning one row whose columns are the expected numbers in any order. Verify the reference SQL against the admin portal before trusting it.

## Architecture

PepSight is a two-node LangGraph state graph:

```
START -> model --(tool calls?)--> tools --+
           ^                              |
           +------------------------------+
           |
           +--(no tool calls, or step limit)--> END
```

- **State**: the message list (user question, model replies, tool results) plus a model-call counter.
- **model node**: sends the system prompt and messages to the model (through subAPI) with three tools bound, and records tokens, latency and finish reason in the trace.
- **tools node**: runs every requested tool call against the read-only connection and appends the results; invalid JSON arguments come back as an `ERROR:` result the model can correct.
- **Routing**: back to `tools` while the model asks for tools and the step limit (default 12 model calls) is not reached; otherwise end.

**Tools:**

| Tool | What it does |
|---|---|
| `get_business_glossary` | Returns `pepsight/knowledge/glossary.md`: plan ids, status codes and the admin portal's definitions (current plan, referrals created, ...). Business rules live in backend code, not the database, so the agent cannot discover them by exploring. |
| `list_tables` | Lists every table in the `public` schema. |
| `run_query` | Runs one `SELECT`/`WITH` statement (validated in code), returns at most 50 rows. Also used to read `information_schema` for columns. |

**Read-only safety**, three layers: the system prompt; `validate_sql` rejecting anything but a single read statement; and the database session itself (`default_transaction_read_only=on`, 15s statement timeout), so even a statement that slips past validation cannot write.

## Project layout

```
PepSight/
├── pepsight/
│   ├── llm.py      # model client config (gateway URL, model, effort)
│   ├── agent/      # LangGraph agent (graph.py) and system prompt
│   ├── tools/      # glossary, list_tables, run_query + registry
│   ├── knowledge/  # glossary.md - business definitions and status codes
│   ├── db/         # read-only database connection
│   └── tracing/    # per-run step trace: model calls, tool calls, tokens, latency
├── evals/
│   ├── cases.yaml  # golden set (20 cases)
│   ├── grading.py  # pass/fail graders
│   ├── run_evals.py
│   └── results/    # eval run outputs (gitignored)
├── spikes/         # kept as evidence, not maintained: raw_loop.py (Tuesday's hand-written
│                   # loop), Wednesday's framework spikes (need pydantic-ai-slim)
├── traces/         # run traces (gitignored)
├── tests/
├── scripts/        # start-subapi.sh
├── subAPI/         # vendored local model gateway
├── DECISIONS.md    # dated decision log
└── .env.example
```
