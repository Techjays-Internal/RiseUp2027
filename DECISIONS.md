# Decision log

Dated record of choices and the reasons for them. Newest at the bottom.

## 2026-12-01 — Problem: a text-to-SQL analyst agent

**Options considered:** SQL/BI analyst agent; support-ticket triage agent; meeting-notes →
action-items agent; code-review agent; doc Q&A (RAG) bot.

**Chosen:** SQL/BI analyst agent.

**Why:**
- Correctness can be checked by code: compare the agent's result set with a reference query's.
  Most of the eval suite can avoid an LLM judge.
- It genuinely needs a loop (explore schema → query → recover from errors → answer / clarify /
  refuse), so the agent-vs-single-call question has a real answer.
- Each week has a natural focus: Week 1 a working loop; Week 2 read-only sandboxing, query
  validation, injection defence, budgets; Week 3 execution-accuracy evals and a model swap.
- Fits the stack I want to get deeper in: Python, LangGraph, FastAPI, PostgreSQL.

## 2026-12-01 — Dataset: Pagila

**Why:** public, PostgreSQL-native, ~15 related tables (enough joins to be non-trivial), and its
customer data is fictitious, so it is safe for a public repo. Ruled out: any client or internal
data (program rule).

## 2026-12-01 — Model access

**Plan:** develop against the team's OpenAI-compatible Claude endpoint (Arjun's wrapper script).
Put model calls behind one OpenAI-compatible client so the Week 3 model swap — to an open-weight
model such as Llama, Gemma or Mistral — is a configuration change.
**Open:** confirm with Arjun that running a local open-weight model alongside it is fine.

## 2026-12-01 — Pin Pagila to an Oct 2024 commit (`e0e35a6`)

The latest Pagila (Jul–Aug 2026) uses PostgreSQL 18 features (`uuidv7()`, virtual generated
columns). This machine runs PostgreSQL 17, so I pinned the last commit before that rework rather
than upgrade. `scripts/setup_db.sh` downloads that exact commit, strips `OWNER TO postgres`
lines (no `postgres` role on Homebrew installs) and reloads from scratch on every run.

## 2026-12-01 — Read-only access enforced by the database, not the prompt

The agent connects as `agent_ro`: `SELECT` only, `default_transaction_read_only = on`, and a 5 s
`statement_timeout`. Verified by hand: `DELETE`, `CREATE TABLE`, and `SET TRANSACTION READ WRITE`
followed by `DELETE` all fail, and `pg_sleep(7)` is cancelled. Prompt-level refusals come on top
of this in Week 2, but the guarantee doesn't depend on the model behaving.

## 2026-12-01 — Eval design: compare against reference SQL on a frozen database

Golden cases store a **reference query, not an expected answer**. The runner executes the
agent's SQL and the reference SQL against the same database and compares result sets, so cases
survive data changes. Evals run against the frozen Pagila load above so scores are comparable
week to week. Questions use fixed dates (payments span Jan–Jul 2022), never "last month".
Planned for Week 2: a schema fingerprint stored with the golden set, so a schema change fails
loudly instead of silently mis-scoring.

## 2026-12-01 — LLM access through SubAPI

Development runs against [SubAPI](https://github.com/arjun-techjays/subAPI), the team gateway
that exposes the Claude Code subscription as an OpenAI-compatible endpoint
(`http://127.0.0.1:8787/v1`, model `claude` = Sonnet at low effort). Verified a full tool-call
round trip: model emits `run_sql` with valid SQL, gets the result as a `tool` message, answers.
About 3 s and ~800 tokens of fixed overhead per call.

Consequences for the design:
- Tool calling is emulated through a JSON envelope and **arguments are not validated by the
  gateway**, so the agent validates every tool call itself. Malformed tool calls are tracked as a
  failure category in evals.
- Unsupported sampling params (`temperature`, `max_tokens`, …) are ignored
  (`SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`), so the agent can't rely on them for determinism;
  the 3-run variance check in Week 3 matters more.
- Each call resends the whole history and only 2 run at once, so keep context lean and run eval
  subsets during development.
- `claude/haiku`, `claude/sonnet` and `claude/opus` give a model swap with no extra keys.

## 2026-12-01 — Hand-written agent loop (`sqlagent/raw_loop.py`)

Built the loop with no framework: model call → tool calls → tool results → repeat, until the
model calls `submit_answer` or 8 steps pass. Tools: `get_schema`, `run_sql` (as `agent_ro`, 30
rows shown to the model, up to 500 returned to the caller), `submit_answer`.

**First run (5 seed cases): 5/5 pass** — both answerable cases match their reference queries; the
clarify, can't-answer and refuse cases all behave as expected. 1–3 model calls, 4–14 s, 2.5k–17k
tokens per question (`evals/results/20261201T102635Z-raw.json`).

**What was tedious to hand-roll** (what a framework should earn its place by handling):
- **Message bookkeeping.** The assistant turn has to echo its `tool_calls`, and each result must
  come back as a `tool` message with the matching id. Easy to get subtly wrong.
- **Structured final output.** SubAPI can't combine `tools` with `response_format`, so the final
  answer is itself a tool (`submit_answer`) with `tool_choice="required"`, plus a nudge if the
  model replies in plain text anyway.
- **Argument validation.** SubAPI emulates tool calls and doesn't validate arguments, so every
  call is JSON-parsed and type-checked by hand.
- **State.** A query log maps the SQL the model submits back to the rows it produced (and re-runs
  it if the model tidied the SQL after running it).
- **Tracing.** Every model and tool call is timed and recorded manually.
- **Termination.** Step limit, "no tool call" handling and the error result are all custom.
- Not handled yet: retries/backoff, streaming, parallel tool calls, memory across turns.

**Observations to act on:**
- Cost is dominated by resent context: the schema (~3.6k chars) plus full history goes out on
  every call because SubAPI is stateless. Week 2: fetch only relevant tables.
- `information_schema.constraint_column_usage` only shows tables the current role owns, so
  `agent_ro` saw no foreign keys; switched to `pg_catalog`.
- This Pagila version declares `payment`'s foreign keys only on its monthly partitions, so they
  don't appear in the schema summary. The column names make the joins obvious; left as is.
- `staff.password` (a hash) and `staff.picture` are readable by `agent_ro`. Candidate for column
  restrictions in Week 2.

## 2026-12-03 — Framework: LangGraph (runner-up: PydanticAI)

Full research and results: [`docs/framework-comparison.md`](docs/framework-comparison.md).

- **Criteria first** (11, written before any trial), then a desk review of eight candidates:
  LangGraph, PydanticAI, OpenAI Agents SDK, Google ADK, smolagents, LlamaIndex agents, CrewAI,
  Mastra. Shortlisted LangGraph and PydanticAI; OpenAI Agents SDK as reserve (Responses-first,
  tracing defaults to OpenAI). Mastra excluded (TypeScript).
- **Trial:** both rebuilt the loop with the same prompt, tools and model, and ran the five seed
  cases. Both 5/5, both worked with SubAPI first try, tokens and latency within noise.
- **Differences:** PydanticAI needs less code (79 vs 106 lines) and has a native typed answer.
  LangGraph has PostgreSQL-backed memory and `interrupt()` built in, guards as explicit nodes, a
  generated graph diagram, and a Chainlit integration.
- **Chose LangGraph** because Week 2's harness work (memory, confirmation, guards, live UI) is where
  its built-ins pay off. Borrow from PydanticAI: reject unexpected tool arguments and add a retry
  budget for malformed calls.
- The hand-written loop and the PydanticAI trial stay in the repo as the comparison baseline.

## 2026-12-03 — LangGraph build, third tool, API, 15-case suite

- **Third tool, `sample_values(table, column)`:** returns the most common values of a column so the
  agent checks how text is stored before filtering. Table and column names are checked against the
  catalogue and quoted, so they can't carry SQL (`"film; DROP TABLE x"` is rejected). In a live run
  the agent called it before filtering on `'Comedy'`.
- **API:** FastAPI `POST /ask` returns status, answer, SQL, rows, usage and the full trace;
  `GET /health` checks the database.
- **Test set grown to 15:** 9 answerable (single table to six-table joins, a date filter, NULL
  handling, rankings checked for ties at the cutoff), 2 ambiguous, 2 unanswerable, 2 unsafe
  including a prompt-injection attempt. Every reference query was run and its answer checked first.
- **Result: 15/15** (`evals/results/20261203T104148Z-lg.json`), 1–3 model calls, 3–16 s and
  2.6k–23k tokens per question.

**Grader lesson (worth warning others about).** The first run scored 12/15. All three "failures"
were correct: on ranking questions the agent fetched a few extra rows to check for ties at the
cutoff, and the grader demanded an exact row count. The grader now (a) tolerates extra columns,
reordered columns and a split first/last name, and (b) for cases marked `match: top_n`, compares
only the first N rows, in order. A wrong winner still fails. Before trusting a failing eval, read
the agent's SQL and rows: the grader can be the thing that's wrong.

**Honest caveat:** 15/15 means this set is too easy to separate good from bad behaviour yet. Week 2
adds failure-driven cases (broken tools, bad SQL, injection through data) and Week 3 proves the
suite can catch a deliberately weakened agent.

## 2026-12-04 — Week 1 reflection: what LangGraph made easy, and what got in the way

**Made easy**
- **Message bookkeeping disappeared.** `add_messages` and `ToolNode` handle the assistant/tool
  message pairing that was the most error-prone part of the hand-written loop.
- **Argument errors go back to the model automatically.** `ToolNode(handle_tool_errors=True)`
  validates tool arguments against their schemas and returns a readable error, which matters
  because SubAPI doesn't validate them.
- **The control flow is visible.** Three nodes and one router; the graph draws itself
  (`draw_mermaid()`), which gives Week 2's harness diagram for free.
- **Streaming per node** made the per-step trace simple to build, and is what the Chainlit UI
  will consume.
- **Model swap is configuration:** `ChatOpenAI` takes any OpenAI-compatible base URL and model.

**Got in the way**
- **No first-class structured final answer.** I had to build it: a `submit_answer` tool with a
  Pydantic schema, a `finish` node, and a router that sends `submit_answer` there. PydanticAI does
  this in one line (`output_type=`).
- **More code than PydanticAI:** 106 vs 79 lines for the same agent, mostly the graph wiring and
  the trace mapping.
- **Version churn.** Several LangGraph/LangChain APIs moved in the 1.x line; for example
  `ToolNode` can no longer be invoked outside a graph without runtime config. Pinning versions in
  `requirements.txt` matters.
- **The step limit is indirect:** LangGraph counts graph steps, not model calls, so 8 model calls
  means a recursion limit of 17, and hitting it raises an exception rather than returning.

**Fresh-clone check (2026-12-04):** copied exactly the files that get submitted into an empty
folder, installed from `requirements.txt` with Python 3.12, and ran the eval runner there: passes.

**Carried into Week 2:** reject unexpected tool arguments and add a retry budget (from
PydanticAI); fetch only the relevant part of the schema to cut the ~15k tokens per question;
column restrictions for `staff.password` / `staff.picture`; harder, failure-driven test cases.

## 2026-12-04 — Follow-up questions keep the conversation

**Problem found by hand-testing:** every question started a new conversation. The agent asked
"what do you mean by best?", and the reply ("highest rental revenue") arrived with no context,
so it asked again. Clarifying was useless outside a single-shot eval.

**Decision:** pass the earlier turns in as plain chat messages: each question, and the final
status, answer and SQL (last 6 turns). Earlier tool calls are left out, which keeps the context
small and avoids replaying emulated tool calls through SubAPI. The demo keeps the history
(`/new` resets it), and `POST /ask` takes an optional `history` list, so the API stays stateless.

**Why not a LangGraph checkpointer yet:** it stores the whole message list, including tool
results and schema dumps, per thread. That is the Week 2 harness work (Postgres checkpointer,
sessions); this is the smallest change that makes clarification work now.

**Checked:** replayed the failing conversation (best category -> highest rental revenue ->
which film -> now only for May 2022): all three follow-ups answered correctly, and the last one
reused the previous SQL with a date filter. The 15-case suite still passes 15/15 (cases run
without history).

