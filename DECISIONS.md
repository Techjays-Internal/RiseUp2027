# Decision Log

Dated record of choices made while building PepSight and the reasons for them.

## 2026-12-02 - Problem: database question agent over Pepcare

**Decision:** Build an agent that answers analytics questions about Pepcare data.

**Why:** Pepcare already needs internal admin analytics, so the agent has a real user and real questions. Text-to-SQL needs multiple steps (find tables, inspect columns, write SQL, recover from errors), which justifies an agent loop. Answers can be checked against reference SQL, which makes evals concrete.

## 2026-12-02 - Data source: Pepcare dev database

**Decision:** Point the agent at the Pepcare dev Postgres database.

**Why:** Dev holds dummy data only (no real PHI), and it has the real schema, so the agent learns to work with actual table and column names rather than a simplified copy.

## 2026-12-02 - Read-only, enforced at the database

**Decision:** The agent connects with a Postgres role that has SELECT only. Write requests are refused in the answer, but the real guarantee is the role, not the prompt.

**Why:** A prompt instruction like "never write" can be ignored or bypassed through prompt injection. A read-only role cannot. `check_env` warns if the configured user can INSERT.

## 2026-12-02 - Status codes are not in the database

**Decision:** Note for Week 1 tool design: the agent will need a way to look up what integer status codes mean.

**Why:** Pepcare stores statuses as integers (`referral_user_mapping.status = 5` means ACCEPTED TREATMENT) and the meanings live only in Django model `choices`, not in the database. Schema inspection alone cannot tell the agent what `5` means, so example questions 2 and 3 will fail without a glossary or code-lookup tool. This is expected to be a top failure category.

## 2026-12-02 - Raw agent loop (Week 1 Tuesday)

*Code: `spikes/raw_loop.py` (the loop as it stood after the 2026-12-03 switch to subAPI's OpenAI-compatible format; superseded by LangGraph on 2026-12-04).*

**Decision:** Hand-written loop on the Anthropic Messages API, no framework. Two tools: `list_tables` and `run_query` (column inspection goes through `run_query` against `information_schema`, which keeps the tool count at two). Max 12 model calls per run.

**Guards in place:** the session is read-only at the Postgres level (`default_transaction_read_only=on`) with a 15s statement timeout; `run_query` also rejects anything that is not a single SELECT/WITH so the model gets an actionable message instead of a database error; results are capped at 50 rows and 200 chars per cell.

**What was tedious to hand-roll** (updated 2026-12-04 for the OpenAI-format loop used since the subAPI switch):
- **Message bookkeeping.** Each round the assistant's tool-call message must be appended, then one `role: "tool"` message per call carrying the matching `tool_call_id`. One wrong or missing id breaks the next request.
- **Finish reasons.** `tool_calls`, `stop`, `length` and `content_filter` each need their own branch; forgetting one silently ends the run without an answer.
- **Tool schemas.** JSON Schema written by hand, kept in sync with the Python function signatures by hand.
- **Argument validation.** subAPI emulates tool calling and does not validate arguments, so the loop parses the JSON itself and turns malformed arguments into an `ERROR:` message the model can act on.
- **Tracing.** Timing, token counting and result previews had to be threaded through every step manually.
- **Not built yet:** retries with backoff, streaming, state across turns, loop detection. Together with the list above, this is the scorecard each framework is judged against on Wednesday.

## 2026-12-04 - Framework: LangGraph (Week 1 Wednesday)

**Decision:** Rebuild PepSight's loop on **LangGraph** (`langgraph` 1.2.25 with `langchain-openai` 1.8.6), keeping tools, safety checks, prompt, trace format and evals framework-free.

### Options considered

I started from nine frameworks and ruled six out against PepSight's needs: one agent, a simple tool loop, works with subAPI (OpenAI Chat Completions format), keeps the trace visible, safe next to a database.

| Framework | Result | Reason |
|---|---|---|
| Claude Agent SDK / Anthropic tool runner | Out | Anthropic API format; subAPI only speaks OpenAI's |
| Google ADK | Out | Built around Gemini / Google Cloud |
| CrewAI | Out | Multi-agent teams; PepSight is one agent |
| AutoGen / Microsoft Agent Framework | Out | Multi-agent; project reorganised several times |
| smolagents | Out | Its main idea executes model-written code, a risk next to a database |
| LlamaIndex | Out | Ready-made text-to-SQL hides the loop: less control, less learning |
| Pydantic AI | Shortlist | Simple, typed, validates tool arguments |
| LangGraph | Shortlist | Most control: state, checkpointing, approval steps |
| OpenAI Agents SDK | Shortlist | Simple, built-in guardrails and tracing |

**Paper comparison** cut the OpenAI Agents SDK: its headline features (tracing dashboard, Responses API) depend on OpenAI's platform and are lost behind subAPI, and Pydantic AI offered the same simplicity plus argument validation.

### Spikes

Both spikes (`spikes/pydantic_ai_spike.py`, `spikes/langgraph_spike.py`) reuse PepSight's real `list_tables` / `run_query`, system prompt and read-only connection, so only the loop differs. Same question: "How many practices are currently on the Pro plan?"

| | Pydantic AI | LangGraph |
|---|---|---|
| Worked with subAPI | After a fix: tools are `strict` by default and subAPI rejects that (400) until `strict=False` | First try, no changes |
| Other friction | Promotional banner; a deprecation warning inside a 77-line script | None |
| Framework code | 77 lines | 77 lines |
| Model calls / tool calls | 5 / 8 | 6 / 9 |
| Input tokens / time | 34.7k / 44.5s | 36.8k / 52.5s |
| Tokens per step | Yes | Yes |
| Latency per step | Built in (`duration`) | Not in messages; needs a callback handler |
| Answer | 12 | 11 (matches the admin portal) |

Tokens and time are within run-to-run noise: same model, same work. The answer difference is **not** a framework effect (see below).

### Why LangGraph

On the spikes alone Pydantic AI was the better fit for a one-question, one-answer agent. The deciding factor is how PepSight will be used:

- **Follow-up questions are certain.** "How many referrals in the last 30 days?" then "how many are virtual?" needs conversation memory. LangGraph has threads and checkpointers (memory, SQLite, Postgres) built in; with Pydantic AI I would store history myself.
- **The product will grow.** The target is the Pepcare admin analytics team, with likely approval steps, multi-step flows and possibly specialist agents later. LangGraph is the most mature option for that (`interrupt()`, custom nodes, checkpoints).
- **Learning value.** Three weeks of hands-on LangGraph carries over to Pepcare and to future agent projects; learning the framework I would not use in production would not.

### Trade-offs accepted

- Steeper learning curve: graphs, state, and the LangChain layer underneath.
- Heavier dependencies (LangChain core, LangSmith client, graph packages).
- Per-step latency for the trace needs my own callback handler.
- Persistence for a real product may still live in Pepcare's own Django tables (audit and HIPAA control), which narrows the checkpointer advantage.

**Protection:** the framework stays a thin layer. Everything valuable (tools and safety checks, read-only connection, prompt, business glossary, trace format, eval cases) is framework-free, so a later switch costs roughly the 77 lines a spike took.

### What the spikes taught me

The two frameworks returned 12 and 11, and earlier runs of the hand-written loop returned 13. The admin portal shows **11**. Recomputing every definition on the dev database:

| Definition of "on the Pro plan" | Count |
|---|---|
| `practice_master.subscription_plan_details_id` points to Pro | 13 (adds practices 165, 172) |
| Any active, unexpired Pro subscription row | 12 (adds practice 330) |
| Latest active practice-level subscription row is Pro (admin portal, `admin_support/services/analytics_service.py::_practice_plan_breakdown`) | **11** |

Practices 165 and 172 keep a stale Pro link from subscriptions that ended in 2024; practice 330 has an old Pro row still marked active next to a newer Basic one. The model picked a different, reasonable definition on different runs because the correct one lives only in backend code. **The framework runs the loop; it does not decide the answer. Business definitions do.** Next step: give the agent a business glossary (current plan, status code meanings) and make this question eval case #1 with expected answer 11, run several times.

### For the real product

subAPI and dev data are bootcamp-only. A production Pepcare deployment would touch PHI and needs a BAA-covered model provider plus Pepcare's HIPAA rules (no PHI in logs or traces, encryption, RBAC, audit logging).

## 2026-12-04 - Rebuild on LangGraph, business glossary tool, first eval suite

**Rebuild:** the hand-written loop (`agent/loop.py`, kept as evidence in `spikes/raw_loop.py`) was replaced by a two-node LangGraph graph (`agent/graph.py`): `model` -> `tools` -> `model` until the model stops asking for tools or hits the step limit (12 model calls). Tools, the read-only connection, the trace format and the prompt carried over unchanged in shape; only the loop moved into the framework. The trace is filled from inside the two nodes (tokens and finish reason from `usage_metadata` / `response_metadata`, latency timed per node).

**Third tool - `get_business_glossary`:** returns `pepsight/knowledge/glossary.md`, written from the admin portal code (`admin_support/services/analytics_service.py`) and Django model `choices`. It holds the definitions the database cannot reveal: a practice's current plan, "referrals created" excludes drafts, every status/type code meaning, rolling vs calendar time ranges, and the fact that there is no appointments table. The prompt tells the agent to read it before plan/status/count questions and to let it override names inferred from the schema.

**Why a tool, not more prompt:** the glossary is only paid for when needed (the refusal case used 2.6k tokens and no tools), it can grow without bloating every call, and the trace shows whether the agent consulted it - which an eval can check.

**Effect on the Pro question** (same question, same model):

| | Hand-written loop, no glossary | LangGraph + glossary |
|---|---|---|
| Answer | 13 / 12 / 11 across runs | 11 |
| Model calls | 7 | 3 |
| Input tokens | ~57k | ~19-23k |
| Time | ~62s | ~20-23s |

The gain came from the glossary, not the framework: the agent stopped exploring to guess definitions.

**Eval design** (`evals/cases.yaml`, `evals/grading.py`, `evals/run_evals.py`):
- **13 cases**: 10 numeric (plans, referrals, outcomes, evaluations, BAA, doctor activations), 1 refusal, 1 ambiguous, 1 missing-data.
- **Live reference SQL instead of hard-coded numbers.** Expected values are computed at eval time, so dev data changing (new referrals every day, rolling 30-day windows) does not break the suite. Each reference query encodes the admin portal's definition, checked against the portal for the Pro count.
- **Headline grading.** The prompt requires a first line containing every number asked for, and the grader only looks there. A correct number mentioned below a wrong headline fails, which is how a user reads it.
- **Trajectory check (`must_call`).** Plan questions must call the glossary, so a lucky guess without it fails.
- **Any non-`answered` outcome fails** (step limit, truncation).

**First run (2026-12-04): 13/13 passed**, average 26.1k tokens and 24.3s per case. The slowest was the ambiguous question (6 calls, 72k tokens, 62s).

**Why 13/13 is not "done":**
- The glossary was written while looking at these same questions, so this set measures whether the glossary is applied, not how the agent handles a question the glossary does not anticipate. Week 3 needs cases written without looking at the glossary.
- One run per case. The variance problem (13/12/11) only showed up across repeated runs; Week 3 should run each case several times.
- The `clarify_or_assume` and `no_data` graders are keyword checks. The ambiguous case's answer was genuinely good (it defined "activity" as referrals sent + received + evaluations + progress reports and showed the breakdown), but a bad answer containing any "?" would also pass. Candidate for an LLM judge in Week 3.

## 2026-12-04 - Harder eval cases: 4/7 failing to 20/20 by extending the glossary

**Why:** the first suite passed 13/13, which said more about the suite than the agent: its questions were common ones the glossary already answered. Seven harder cases were added from real admin portal metrics in `admin_support/services/analytics_service.py`, whose rules are not visible in the database: trial-to-paid conversion, trials ending soon, gone-quiet doctors, unopened referrals, a percentage, a casual rephrasing of the Pro question, and unclaimed providers as a control. A "cancellations in the last 30 days" case was dropped because the dev data has no cancellations at all, so it could not distinguish right from wrong.

**First run of the 7 new cases: 4/7.** Each failure was read in its trace before changing anything:

| Case | Agent | Correct | Cause |
|---|---|---|---|
| `trial_to_paid_90_days` | 182 eligible | 187 | Used the stored trial `end_date`; the portal uses `start_date + 60 days` (`TRIAL_DURATION_DAYS`). |
| `unopened_referrals_14_days` | 598 | 804 | Treated `referral_user_mapping.status = 2` as unopened. The portal's "sent" = doctor-recipient, active mapping on an ACTIVE referral; "opened" = a `referral_activity` STATUS_CHANGED row to `'Active'`. (`first_opened_at` looks right but gives 806.) |
| `trials_ending_next_7_days` | 1 | 2 | Practice 374's trial ended today at 00:00. The agent compared timestamps (already over); the portal compares calendar days (0 days left, counts). The agent's reading was defensible, so this was a question of which definition is right, not an agent bug. |

**Decision on the ambiguous trial case:** follow the admin portal (calendar days, windows inclusive of both ends and today) rather than reword the question, because PepSight's answers should match what admins see in the portal.

**Fix:** glossary only, no code. A new "Trials" section (60-day trial length, converted = latest row paying, exclude paying practices, calendar-day inclusive windows) and "sent" / "opened" / "unopened for N days" definitions under Referrals.

**It took two rounds for the trial case:** after the first edit the agent used start + 60 days but wrote `trial_end < current_date` and got 186. Making "both ends and today are included" explicit gave 187.

**A flaky case surfaced on the full re-run (19/20):** `gone_quiet_doctors` passed (253) on its first run and failed (288) on the next. The agent's own answer said 35 of the 288 had never logged in; 288 - 35 = 253. The portal excludes never-logged-in doctors (invited or unclaimed, not inactive). Same pattern as the 13/12/11 Pro answers: a missing definition makes the agent guess, and guesses vary between runs. Added the definition to the glossary, then ran the case 3 times: 253 each time (32k-60k tokens, so the answer is stable but cost still varies).

**Result:** final full run **20/20**, average 26.5k tokens and 22.0s per case (`evals/results/eval-20261204T134221Z.json`).

**Lessons:**
- A suite that passes on the first run is probably too easy. Harder cases were what found the missing knowledge.
- Read the failure before fixing: one of three failures was an ambiguous definition, not a wrong agent.
- One passing run is not evidence of correctness. Re-run cases that depend on a definition; Week 3 should run every case several times and report pass rate.
- Every fix today was knowledge, not code. The glossary is now the main thing that makes PepSight correct, so it needs an owner and has to change when backend rules change.

## 2026-12-04 - Week 1 reflection

### What LangGraph made easy

- **The loop became a picture.** On Tuesday the agent was a `while` loop with message bookkeeping, finish-reason checks and a step counter tangled together. In LangGraph it is two nodes (`model`, `tools`), three edges and one routing function. Reading `build_graph` is the same as reading the diagram in the README, and `get_graph().draw_mermaid()` draws it from the code itself.
- **Message bookkeeping disappeared.** The `add_messages` reducer appends every model reply and tool result to the state, so nodes only return what is new. On Tuesday, getting tool results back in the right order with the right ids was the most error-prone part.
- **Tool calls arrive parsed.** `AIMessage.tool_calls` is already a list of name, arguments and id, and malformed JSON arrives separately as `invalid_tool_calls`. That second list matters because subAPI only emulates tool calling: broken arguments become an `ERROR:` result the model can correct, instead of a crash.
- **Changing the flow is cheap.** A sanity-check step before the final answer, a human approval pause (`interrupt`) or a history-trimming step would each be one node and one edge, without touching the tools.
- **Memory is already within reach.** Follow-up questions ("last 30 days?" then "how many were virtual?") need a checkpointer and a `thread_id`, not a rewrite. This was the deciding reason for LangGraph over Pydantic AI, and nothing built this week has closed that door.

### What got in the way

- **Weight for a small graph.** Two nodes pull in LangGraph, LangChain core, langchain-openai and the LangSmith client. Running the tests on Python 3.14 surfaced a deprecation warning from inside LangSmith that I had to filter in `pytest.ini`, for a library I do not use.
- **Layers between me and the request.** `ChatOpenAI` wraps the OpenAI SDK, which talks to subAPI, which runs the Claude CLI. When something is off (a rejected `strict` flag, unsupported `max_tokens`, message content arriving as a list of parts instead of a string), there are three places to look. I set `max_retries=0` so retries stay visible instead of silently doubling cost.
- **Tracing was still mine to build.** LangGraph's own observability points to LangSmith. The bootcamp trace (per-step tokens, latency, finish reason, tool inputs and results) is written by my own code inside the two nodes, the same as in the hand-written loop.
- **For one question, the framework did not change the answer.** The biggest jump this week (Pro count 13/12/11 to a stable 11, 7 model calls to 3, ~62s to ~20s, 4/7 to 20/20 on the hard cases) came entirely from the business glossary. LangGraph runs the loop well; it does not know what "current plan" means.

### What I would tell myself on Monday

1. **Write the eval cases before trusting any answer.** The first wrong answer (13 practices) looked perfectly reasonable. Only comparing it with the admin portal showed it was wrong.
2. **Business definitions are the product.** The database stores codes and rows; the meaning lives in backend code. A text-to-SQL agent is only as correct as the glossary it is given, so the glossary needs an owner and has to change when backend rules change.
3. **An eval that passes on the first run is too easy.** 13/13 taught me nothing; 4/7 on harder cases found three missing rules and one ambiguous definition.
4. **Read every failure before fixing it.** One of the three failures was my own reference SQL being stricter than the question, not the agent being wrong.
5. **Keep the framework thin.** Tools, safety checks, prompt, glossary, trace and evals are framework-free. Only `agent/graph.py` imports LangGraph, so the framework choice stays reversible.

### Known limitations going into Week 2

- **The database user can still INSERT.** Writes are blocked by the read-only session and SQL validation, but the proper fix is a read-only database role.
- **Each eval case runs once.** `gone_quiet_doctors` passed, failed, then passed again after a fix. Pass rate over several runs is a better measure than one pass.
- **Two graders are keyword checks** (`clarify_or_assume`, `no_data`) and would pass some bad answers.
- **Cost per run varies widely** for the same answer (32k to 60k tokens across three runs of one case). Per-run token and cost budgets are Week 2 work.
- **No memory yet.** Each question is answered on its own; follow-up questions are the first feature to add.
- **Bootcamp-only setup.** subAPI and the dev database are for learning. A production Pepcare version would touch PHI and needs a BAA-covered model provider, no PHI in logs or traces, encryption, RBAC and audit logging.

## 2026-12-04 - Fix: list_tables was silently capped at 50 tables

**Found by:** reading the trace of the referral question. `list_tables` returned "50 rows (truncated...)" although the dev database has 102 tables, so the model never saw tables later in the alphabet (`subscription_*`, `user_*`, `virtual_*`). It recovered that run by searching `information_schema`, but it would have cost rounds or failed on other questions.

**Cause:** the 50-row cap meant for `run_query` results was shared by `list_tables`.

**Fix:** `list_tables` returns every table; only `run_query` stays capped. Covered by `test_list_tables_returns_every_table_beyond_row_cap` and `test_run_query_still_caps_rows`.

**Same trace also showed:** rounds 4-6 of 7 (about a third of the run's time and tokens) went to guessing what `referral_type` 1 and 2 mean, because those meanings live only in Django `choices`. This is the status-code gap predicted on 2026-12-02 and the top improvement candidate.

## 2026-12-03 - Model access through subAPI instead of an Anthropic API key

**Decision:** Call the model through subAPI, a local OpenAI-compatible gateway that runs the signed-in Claude Code CLI, using the `openai` Python SDK. The Anthropic SDK and `ANTHROPIC_API_KEY` were removed. subAPI is vendored in `subAPI/` so the repo is self-contained, started by `scripts/start-subapi.sh` on Node 22.

**Why:** This is a bootcamp project, not a client deliverable, and the bootcamp lead pointed to subAPI as the way to run on the company Claude subscription without a metered key. Using the OpenAI-compatible format also means moving to a real provider later is a `.env` change (`PEPSIGHT_BASE_URL`, `PEPSIGHT_API_KEY`, `PEPSIGHT_MODEL`), not a code change.

**Trade-offs accepted:**
- **Tool calling is emulated.** subAPI puts tool schemas into the prompt and parses a JSON reply; arguments are not schema-validated and `strict` is rejected. The loop therefore handles invalid JSON arguments itself and returns an `ERROR:` tool message the model can act on.
- **No `max_tokens` or sampling parameters.** subAPI rejects them. Effort is passed as `reasoning_effort`.
- **Extra overhead.** Each request starts a Claude Code process with its own instructions. A first live run took about 4-14s per model call and ~2.3k input tokens on the first call before any schema was read.
- **No dollar cost per run.** Usage comes out of a subscription allowance that resets on a time window. Week 2's cost figure will be token counts priced at published API rates.
- **The gateway must be running** whenever the agent or evals run, including during evaluation.

**First live check (stubbed database):** the loop ran 4 model calls and 5 tool calls, including two parallel pairs. The stub returned the same fake count for every query; the agent noticed the results were inconsistent and declined to report a number instead of hallucinating one.

## 2026-12-02 - Model: Claude Opus 5.5 at medium effort

*Superseded in part on 2026-12-03: the model is now selected as `claude/opus` through subAPI.*

**Decision:** `claude-opus-5-5`, effort `medium`, configured through `PEPSIGHT_MODEL` in `.env`.

**Why:** Start with the most capable default model to see what the task needs, then measure whether a cheaper model holds quality once evals exist (Week 3). Effort is set explicitly because it controls depth and cost.

## 2026-12-02 - Language: Python

**Decision:** Python 3.11+.

**Why:** Matches the Pepcare backend, and every agent framework on the Week 1 shortlist has first-class Python support. Framework choice itself is deferred to Week 1 Wednesday, after the raw loop.
