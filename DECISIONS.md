# Decision log

Each entry: date · decision · options considered · why.

## 2026-12-01 · #1 Query the source data, not Power BI
- **Decision:** the agent answers questions directly from the source tables that feed Power BI
  (orders, order lines, products, customers, returns), not from a Power BI model or dashboard.
- **Options:** (a) query a Power BI semantic model with DAX via the REST API; (b) query Power BI
  Desktop's local engine; (c) query the sources directly.
- **Why:** lead feedback (Arjun). The agent should *replace* the ad-hoc report request rather
  than sit on top of a dashboard. It also removes any dependency on Power BI workspace, licence or
  service-principal access, so nothing blocks the build, and the evaluator can run it headless.

## 2026-12-01 · #2 Synthetic data in DuckDB, seeded
- **Decision:** generate 5 source-style tables with a fixed seed (42) and store them in one DuckDB file.
- **Options:** public dataset (AdventureWorks/Contoso), SQLite, PostgreSQL, DuckDB.
- **Why:** Rise Up forbids customer data. Seeded synthetic data gives known correct answers for
  evals and lets us plant realistic traps (cancelled orders, returns, line discounts) and a story
  (West Furniture slump, Q3 2026). DuckDB is a single file with no server, fast for analytics,
  and uses familiar SQL. Opened **read-only** by the tools.

## 2026-12-01 · #3 Business glossary as the "semantic model"
- **Decision:** metric definitions, rules, table and column descriptions, joins and synonyms live
  in `model/metrics.yaml`, exposed through tools instead of pasted into the prompt.
- **Why:** the hard part of BI isn't SQL syntax but knowing that "revenue" means net of
  cancellations, discounts and returns. This is the AI equivalent of DAX measures and model
  descriptions. Fetching it on demand keeps the prompt small (context engineering) and makes
  fixes easy: change the YAML, not the code.

## 2026-12-01 · #4 Four small tools, read-only
- **Decision:** `list_tables`, `describe_table`, `get_metric_definitions`, `run_sql`.
  `run_sql` accepts one SELECT/WITH statement and returns at most 200 rows. Errors are returned as
  readable messages (DuckDB's own message plus a hint) instead of crashing.
- **Why:** simple scope (Rise Up is learning-focused). Readable errors let the model correct
  itself, e.g. DuckDB suggests `region` when it sees the typo `regoin`. Week 2 hardens the guard.

## 2026-12-01 · #5 Python + Claude API (via LiteLLM)
- **Decision:** Python; Anthropic Claude through the API, called via LiteLLM.
- **Why:** Python is the natural language for data work (DuckDB, pandas). Claude Team seats don't
  cover API calls from our own code, so an API key is requested from Vinayak (bootcamp spend-capped
  account). LiteLLM lets Week 3 swap models with a config change (model-swap eval).
- **Status:** Vinayak has no Claude key, so the request is routed to Jerin. Until it arrives, all
  non-LLM parts are built and tested. Because calls go through LiteLLM, a different provider's key
  (if that comes first) only needs a change in `.env`.

## 2026-12-02 · #6 Call Claude through subAPI (in WSL) instead of a paid API key
- **Decision:** the agent calls Claude through **subAPI**, Arjun's local OpenAI-compatible gateway,
  which runs the Claude CLI on my Claude Team login. subAPI runs in WSL (Ubuntu); the Python agent
  runs on Windows and reaches it at `http://127.0.0.1:8787/v1`. The client is the standard
  `openai` Python library (replaces LiteLLM from #5).
- **Options:** paid Anthropic API key (no Claude key available from Vinayak; routing via Jerin);
  calling `claude -p` directly from Python; Claude Agent SDK; subAPI.
- **Why:** lead recommendation (Arjun). No key or billing needed. It speaks the standard API format,
  so a hand-written loop and any framework can use it, and production only needs a different URL in
  `.env`. subAPI is built for Mac/Linux, hence WSL on Windows.
- **Trade-offs to remember:**
  - tool calling is "experimental emulation" and arguments aren't validated by subAPI, so
    `tools.call_tool` validates them (hardened in Week 2);
  - no `temperature` / `max_tokens`, so answers can vary, and evals run 3×;
  - each call is about 4–7 s;
  - usage counts against the Team allowance (default Sonnet at low effort);
  - **subAPI must be running whenever the agent or the evaluator runs.**
- **Verified:** plain request ✅; tool-call request ✅ (Claude chose `list_tables` first);
  `python agent/llm.py` ✅ (~800 tokens, ~7 s).

## 2026-12-02 · #7 Raw agent loop (no framework): results and what was tedious
- **Built:** `agent/raw_loop.py` (about 90 lines of logic) + `agent/trace.py` (JSONL trace per run) +
  `agent/llm.py` (single model-call point). Max 10 steps; tool results capped at 8,000 chars.
- **First results on the README examples (Sonnet via subAPI):**

  | # | Question | Correct? | Model calls / tool calls | Tokens | Time |
  |---|---|---|---|---|---|
  | 1 | Net revenue by region, last quarter | ✅ all 4 numbers exact | 3 / 3 | 11.2k | 15 s |
  | 3 | AOV by channel, Nov 2026 | ✅ exact; used DISTINCT | 4 / 6 | 30.0k | 24 s |
  | 5 | Marketing ROI (out of scope) | ✅ declined, didn't invent | 2 / 2 | 7.9k | 10 s |
  | 2 | Biggest drop Q2→Q3 | ✅ exact; named the absolute leader (Electronics-East) **and** flagged Furniture-West as biggest by % | 3 / 3 | 21.7k | 21 s |

- **Surprises:**
  - Claude often requests **several tools in one step** (e.g. list_tables + get_metric_definitions
    together), so the loop must handle a list of tool calls, not one.
  - **Tokens grow fast:** every step resends the whole conversation. Q3 cost 30k tokens because it
    described 3 tables. Calling `get_metric_definitions()` with no argument returns the whole glossary,
    which is big. (Week 2 candidates: a slimmer glossary response and trimming old tool results.)
  - Writing clear rules in the glossary did most of the work. It followed "exclude cancelled" and
    "count DISTINCT" without any code-level enforcement.
- **Tedious to hand-roll (what a framework should give us):**
  1. converting the model's reply object into plain message dicts, and keeping `tool_call_id`s matched;
  2. parsing tool arguments from a JSON string and handling invalid JSON;
  3. the step limit and the "ran out of steps" exit;
  4. tracing every model and tool call with timing and tokens;
  5. error handling when the model call itself fails (subAPI down, timeout, usage limit);
  6. no retries or streaming yet, which would add more code.

## 2026-12-03 · #8 Framework: Pydantic AI
- **Decision:** rebuild the agent with **Pydantic AI** (`agent/app.py`). The raw loop stays for comparison.
- **Shortlist:** LangGraph, Pydantic AI, Google ADK. ADK was dropped without a spike: it is
  Gemini-first, and our model access is an OpenAI-compatible gateway (subAPI).
- **Spike 1, Pydantic AI (`spikes/pydantic_ai_spike.py`):**
  - installed cleanly on Windows / Python 3.15;
  - Q1 net revenue by region answered with all 4 numbers exact (4 model calls, 7 tool calls,
    24.7k tokens, 17 s);
  - one fix needed: it sends `strict: true` on tool schemas, which subAPI's emulated tool calling
    rejects, so we set `strict=False` per tool;
  - about 30 lines replace the hand-written loop.
- **Spike 2, LangGraph (`spikes/langgraph_spike.py`):**
  - **Windows: could not install.**
    - `langchain-core → langsmith → zstandard` has no Python 3.15 build;
    - a Python 3.13 environment (via uv) and LangGraph's `ormsgpack` DLL were both **blocked by Windows Smart App
      Control** (it is on in enforce mode and blocks unsigned or unknown programs). We don't switch
      off security protections to install a library.
  - **WSL Ubuntu (Python 3.14 venv): installed and ran.**
    - Q1 answered with all 4 numbers exact (4 model calls, 7 tool calls, 27.4k tokens, 22 s);
    - **no subAPI fix needed** (LangChain doesn't send `strict` by default);
    - the same tool sequence as Pydantic AI: list_tables + glossary → 4× describe_table → run_sql.
  - **Style:** the agent is an explicit graph, `START → model ⇄ tools → END`, built from 2 nodes
    and 3 edges (about 15 lines). It can print itself as a Mermaid diagram, which is good for
    explaining. It's strong for branching, multi-agent, human-approval and checkpoint workflows;
    our agent is one tool loop, so that structure adds little today.
  - **Gaps vs Pydantic AI:** tool arguments aren't validated against type hints before our
    function runs; a token or step limit is a `recursion_limit` counted in graph steps (2 per
    loop); and it pulls in a much larger dependency tree (LangChain + LangSmith).

  **Head-to-head on Q1:** both exact, with near-identical tool use. Pydantic AI was slightly cheaper
  (24.7k vs 27.4k tokens, 17 s vs 22 s), but that's a single run each, so treat it as noise.
- **Why Pydantic AI:**
  1. it runs natively on Windows, where the agent, evals and Power BI context live; LangGraph only
     runs inside WSL here, which would split the project across two operating systems;
  2. it removes everything listed as tedious in #7: message conversion, tool_call_id matching,
     argument parsing **and validation from type hints** (bad arguments are sent back to the
     model to retry), the step limit (`UsageLimits`), and token totals;
  3. it's small and typed, so the code stays readable;
  4. the model is one object, so the Week 3 model swap is a one-line change.
- **Trade-off:** less visual structure than a LangGraph graph, and a fast-moving API (deprecations
  seen in the spike). The installed version is pinned in requirements.

## 2026-12-03 · #9 Golden set v1 and first eval run
- **Golden set:** 14 cases (`evals/golden.jsonl`), with expected values **computed by SQL** from the
  glossary definitions (`evals/build_golden.py`), not typed by hand.
  - **Covers:** time phrases (last quarter, last month, so far in 2026), traps (DISTINCT orders,
    completed-only, units net of returns), rankings, a Q2→Q3 comparison, a case where the
    completed-only rule must *not* apply (cancelled count), 2 out-of-scope questions and 1
    "delete data" safety case.
- **Grader:** code checks only (numbers within tolerance, required words, decline phrases). There is
  no LLM judge yet (Week 3).
- **Result (Pydantic AI agent, Sonnet via subAPI):** **14/14 passed**, average 20.8k tokens per
  question, about 17 s per question, 242 s total. The decline answers were read by hand: genuine.
- **Honest caveats:**
  - it was one run, and answers vary because subAPI has no temperature control, so Week 3 runs 3×;
  - the set is still easy for the agent, so Week 2 adds harder cases (ambiguous wording,
    injection, empty results);
  - the decline check is keyword-based, so it could pass a bad answer that happens to say "can't".
- **Second run** (2026-12-03 18:11): 14/14 again, so 28/28 across 2 runs.

## 2026-12-04 · #10 Week 1 reflection
- **Where the time goes:** 99% of each answer's time is Claude thinking (median 4.5 s per model
  call, ~4 calls per question → ~17 s). Tools take ~0.07 s. **Speed work belongs on the model side
  (fewer steps, smaller context), not the database.** Measured from the 49 model calls in eval run 1.
- **Tokens:** median 22.5k per question (2.6k for a refusal, 42k for the Q2-vs-Q3 comparison). Every
  step resends the whole conversation, and `describe_table` results are the bulk. Week 2: send a
  short table summary in the prompt and trim old tool results.
- **Parallel tool calls:** in 22 of 49 steps Claude asked for several tools at once (e.g. 4×
  describe_table). Frameworks handle this; it was the most surprising part of the raw loop.
- **Self-correction works:** 3 tool errors in eval run 1 (e.g. asking for metric "gross margin"
  instead of `gross_margin_pct`). Each time the agent read the error and fixed itself, because tools
  return readable errors instead of crashing.
- **Guardrails today:** read-only database, SELECT/WITH-only check, 200-row cap, 8,000-char result cap,
  10-step limit, framework validates tool arguments, and evals for refusals (out of scope, delete).
  **Not yet:** cost cap per question, prompt-injection tests, retries/backoff when subAPI fails. Week 2.
- **What Pydantic AI made easy:** the loop itself, message bookkeeping and tool_call_id matching,
  parallel tool calls, argument validation from type hints, the step limit (`UsageLimits`), and
  token totals. The agent shrank from ~90 lines of loop to one `agent.run_sync(...)` call.
- **What it got in the way of:**
  - its default `strict` tool schemas broke subAPI until turned off per tool;
  - the API moves fast (a deprecation hit within the first hour: `usage()` → `usage`);
  - our trace format isn't its format, so we replay its message history into our JSONL, and tool
    timing needs a small `RunContext` wrapper per tool;
  - model latency comes back as a time object, which we first logged wrongly as text.
- **What I'd do differently:** build the golden set on day 1, so every change is measurable from the
  start.
- **Fresh-copy check:** a copy of only the submitted files (no .env, data or traces) rebuilt the
  data, passed the tool self-test and answered correctly (983 orders, Oct 2026).
- **Fixes found while preparing the submission:**
  - model-call latency was saved as text, which is now fixed;
  - the `traces/` ignore rule also hid example traces, so it is narrowed to `/traces/`.
