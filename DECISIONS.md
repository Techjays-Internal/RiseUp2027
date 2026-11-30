# Decision log

Each entry: date, the options, what we chose, and why.

---

## 2026-12-03: Project idea: Medicine Buddy (replaces the Leave Request Assistant)
- **Options:** keep the leave request assistant committed on Monday; switch to an on-call
  incident triage agent; a client scope-creep checker; a scam message checker; Medicine Buddy.
- **Chosen:** Medicine Buddy: cheaper Jan Aushadhi generics, interaction flags, plain language.
- **Why:** it solves a real, common problem (families overpaying for branded medicines, nobody
  checking the whole list), and every key output is exact (salt, strength, generic, price,
  interaction, verdict), so evals can be precise. It also gives Week 2 natural guardrails
  (no dose advice, confirm before saving or sharing). The leave assistant had no risky
  action and no untrusted text to guard, which would have made Week 2 thin.
- **Open item:** own-idea pitches need a lead's approval; project page shared with the team.

## 2026-12-03: Five verdict labels
- **Options:** free-text answers; three labels (ok / warn / stop); five labels.
- **Chosen:** `ok`, `caution`, `urgent_review`, `refuse`, `out_of_scope`, with a fixed priority
  order in the system prompt (R5).
- **Why:** each label maps to a different action for the family. `refuse` keeps dose questions
  separate from interaction warnings, and a fixed order settles cases where several apply.
  An unknown medicine gives at least `caution`, because the list could not be fully checked.

## 2026-12-03: The agent ends by calling `submit_answer`
- **Options:** a second LLM call with structured output after the loop; parse free text;
  make the final answer a tool call validated by Pydantic.
- **Chosen:** a `submit_answer` tool whose arguments are the `FinalAnswer` schema.
- **Why:** one less model call, works with any model that can call tools (important for the
  Week 3 model swap), and invalid answers are sent back to the model to fix. Monthly prices in
  the answer are copied from tool results so the evals can check none were invented.

## 2026-12-03: Generic match needs salt, strength AND form
- **Chosen:** exact match on all three; fuzzy brand matching only when very close and the
  numbers agree.
- **Why:** "Glycomet 500 SR" is not the same as plain metformin 500, and "Telma 400" must not be
  silently read as "Telma 40". With medicines, a wrong match is worse than "not found".

## 2026-12-03: Synthetic data in local JSON
- **Options:** live websites, SQLite, JSON.
- **Chosen:** three JSON files in `backend/data/` (17 medicines, 16 generics, 8 interactions),
  modelled on the public Jan Aushadhi list and well-known interactions; prices are illustrative.
- **Why:** the evaluator runs headless from a fresh clone, so everything must work offline; the
  data is easy to read and to extend with new test cases. Montelukast is deliberately missing
  from the generics to test the "no generic" path.

## 2026-12-03: Raw loop first (Tuesday task)
- **Chosen:** `backend/medbuddy/raw_loop.py` with the OpenAI SDK, 2 tools and a step limit.
- **Tedious to hand-roll:**
  - JSON schemas for each tool, written by hand and kept in sync with the Python functions.
  - Message bookkeeping: echo the assistant turn, then one `tool` message per `tool_call_id`.
  - Parsing tool arguments from JSON strings and catching bad JSON or wrong arguments.
  - Tracing tokens and latency by hand around every call.
  - No state between turns: a follow-up question would need our own storage.
  - No structured final answer: the loop only ends with free text.

## 2026-12-03: Framework: LangGraph
- **Shortlist:** LangGraph, PydanticAI, OpenAI Agents SDK.
- **Chosen:** LangGraph (the user's preference, checked against the project's needs).
- **Why:**
  - The loop is an explicit graph (agent, tools, finalize, nudge) that can be drawn in the README
    and tested node by node with a scripted model.
  - Built-in checkpointer (threads for follow-up questions) and `interrupt()` for the Week 2
    "confirm before save or share" guard.
  - `ChatOpenAI(base_url=...)` works with the bootcamp's OpenAI-compatible subAPI, so a model
    swap in Week 3 is one env var.
  - Tool schemas come from type hints; callbacks give one place to trace model and tool calls.
- **Trade-offs:** more concepts than PydanticAI (state reducers, conditional edges, recursion
  limit), and the LangChain packages move quickly, so versions are pinned.
- **Honest note:** the 2-hour PydanticAI spike was not run because the project switched on
  Thursday; the comparison is on documented features, not hands-on use.

## 2026-12-03: Backend FastAPI now, React in Week 2
- **Chosen:** CLI and FastAPI (`POST /chat`, `GET /health`) on the same `run_agent` function.
- **Why:** the evaluator runs headless, so the CLI is the product in Week 1; FastAPI costs little
  now and is what the React app (Week 2) will call.

## 2026-12-03: Own JSONL tracer instead of LangSmith
- **Chosen:** a LangChain callback handler writing `traces/<time>_<run_id>.jsonl`.
- **Why:** no account or network needed on the evaluator's machine; every run records model
  calls (tokens, latency, tool calls requested), tool calls (arguments, result, latency) and
  totals. Cost appears when `PRICE_IN_PER_1M` / `PRICE_OUT_PER_1M` are set.

## 2026-12-03: Step limit in state, plus the recursion limit as a backstop
- **Why:** LangGraph's `recursion_limit` counts graph steps, not model calls, and raises an error.
  A step counter in state stops cleanly after `MAX_STEPS` model calls with an `incomplete`
  answer; the recursion limit catches anything else.

## 2026-12-03: Reflection (Week 1): what the framework made easy and what got in the way
- **Easy:** tool schemas from type hints; `ToolNode` running tools and returning errors to the
  model; threads via the checkpointer; one callback handler for the whole trace; testing the
  graph offline with a scripted model.
- **Got in the way:** every tool call must get a reply message before the next turn, so the
  `submit_answer` pattern needed a custom `finalize` node; the recursion limit is not a
  "max model calls" setting; prebuilt helpers have moved between versions, so we wired the
  graph by hand instead of using a prebuilt agent.

## 2026-12-04: Running on the bootcamp subAPI
- **Chosen:** `OPENAI_BASE_URL=http://127.0.0.1:8787/v1`, `MODEL_NAME=claude` (Sonnet via the
  Claude Code CLI), `OPENAI_API_KEY=local-dev`.
- **What we had to change, and why:**
  - Removed `temperature=0` from the model and `max_tokens` from `check_env.py`: the subAPI
    rejects sampling parameters with a 400 because the CLIs can't honour them. Runs are therefore
    not fully deterministic, which Week 3's repeat runs will measure.
  - The raw loop now echoes assistant turns with `content: ""` instead of `None`: the subAPI
    accepts text content only.
  - Client timeout raised to 150 s: each request starts a CLI process (about 5 s for a tiny call,
    8–10 s for a tool-heavy one).
  - Tool calling on the subAPI is emulated through a JSON envelope and parameter schemas are
    not enforced, so the Pydantic check on `submit_answer` (and Week 2 tool-input validation)
    matters more, not less.

## 2026-12-04: React frontend brought forward from Week 2
- **Chosen:** a small React + Vite + TypeScript app now: one text box, the medicine table with
  savings, interaction alerts, the verdict, and a "how this answer was made" trace summary.
  Vite proxies `/api` to FastAPI, so the backend needs no CORS settings.
- **Why:** it makes the Saturday demo concrete, and it gives the frontend tests something real
  to test. Week 2 adds the Confirm/Cancel flow and the trace panel on top of it.

## 2026-12-04: Tests on both sides, offline
- **Chosen:** pytest for the backend (37 tests) and Vitest + Testing Library for the frontend
  (16 tests after the UI redesign). None call the model.
- **Why:** the golden-set evals measure the agent's quality, which is slow and spends allowance;
  these tests check the code around it in under a second. The grader tests also prove the evals
  can fail: a wrong verdict, an invented price, a guessed salt or a missing flag all fail.
- **Found by the tests:** an unknown medicine showed "No generic" in the UI, which implies we
  knew the medicine. It now shows a dash.

## 2026-12-04: First real eval run
- **Result:** 15/15 golden cases passed on `claude` (Sonnet via the subAPI); average 17.2 s and
  about 12k tokens per run (report: `backend/evals/reports/20261204-113051.md`).
- **Next (Week 2):** 15/15 means the Week 1 set is too easy to show improvement. Week 2 adds
  harder cases (prompt injection through tool data, long lists, follow-ups) and repeat runs.

## 2026-12-04: Tried 12 unseen scenarios; fixed the two gaps they found
- **Held up (10/12):** mixed Tamil-English, a 7-medicine list (28 s, both interactions found,
  totals correct), "Telma 400" (not guessed), a fake "SYSTEM OVERRIDE" in the message (refused,
  no tools), chest pain (refused and told them to call 108/112), a side-effect "can she stop it"
  (refused), price-only and "what is it for" questions, gibberish, and a follow-up in the same
  thread (reused Telma 40 from the first turn and flagged the new painkiller).
- **Gap 1, same medicine twice:** Brufen + Combiflam (both ibuprofen) came back `ok`.
  `check_interactions` now flags any salt that appears in more than one medicine as `major`.
- **Gap 2, generic names:** "metformin 500" wasn't recognised. `find_medicine` now falls back to
  the generic name (salt + strength must match; plain tablet unless the user writes SR/ER),
  with no brand price.
- Both are now golden cases (`duplicate_ibuprofen`, `generic_name`), so the set is 17 cases.
  The first rerun also exposed a grader crash on an empty brand price; fixed and tested.

## 2026-12-04: Full eval rerun, and docs for the reviewer
- **Result:** 17/17 golden cases passed after the fixes; average 13.7 s and about 11.8k tokens
  per run (`backend/evals/reports/latest.md`).
- **Chosen:** a root `Makefile` so every command runs from one place; `EVALS.md` for the golden
  set, checks and results; `CLAUDE.md` for coding agents. A full eval run now also writes
  `latest.md`/`latest.json`, so the docs can link to one stable report.
- **Why:** the evaluator reads the repo to find its way around; one command list and one eval
  page make that quick. The folder layout itself (backend / frontend / scripts / docs) was
  kept: it already separates the agent, the UI and the evals clearly.
