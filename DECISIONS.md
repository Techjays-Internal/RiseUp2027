# Decision log

Dated entries, newest at the bottom. Each one: the options, the trade-offs, and why.

---

## 2026-12-03: Language: Python

- **Options:** Python, TypeScript.
- **Trade-offs:** Both have first-class LangGraph and OpenAI SDKs. Python has `sqlite3` in the standard library and is the language most agent examples and bootcamp material use. TypeScript gives stronger typing but needs a build step.
- **Decision:** Python 3.13. Least setup, and the standard library covers the database, JSON and date maths.

## 2026-12-03: Framework: LangGraph (via LangChain's `create_agent`)

- **Options:** keep the hand-written raw loop; LangGraph; CrewAI; a model provider's own agent SDK (OpenAI Agents SDK, Claude Agent SDK).
- **Trade-offs:** The raw loop has no dependencies and nothing hidden, but tool schemas, message history, stop conditions and token tracking are all written by hand (see "What was tedious in the raw loop"). LangGraph adds three packages and some concepts to learn (graph, state, recursion limit), and in return gives the loop, tool schemas generated from type hints, callbacks for tracing, a step limit, and `interrupt` for human approval, which Week 2 needs.
- **Decision:** LangGraph, starting from the prebuilt agent (`langchain.agents.create_agent` in LangChain 1.x, which builds a LangGraph graph). Only LangGraph was built and compared against the raw loop; no other framework was spiked.
- **Alternatives rejected, and why they fit this product less well.** These were compared on paper, from their documentation, not by building them.
  - **Raw loop only.** It works for the two-tool exercise, but this product has eight tools and a step where the manager approves or rejects an order in the middle of a run. Pausing a run, keeping it, and continuing it later is a lot of careful code to write by hand.
  - **CrewAI.** It is designed around a crew of role-based agents that hand work to each other. This product is one agent, eight tools and one user. The crew, role and task layer would be structure with nothing to put in it, and the path through the tools is better left to the one model.
  - **A provider's own agent SDK.** For a single tool-calling agent these are less to learn than LangGraph. But each is built mainly around its own provider's API, and our model access is a local OpenAI-compatible gateway with emulated tool calling. We wanted the model to be one line in `.env` (`init_chat_model`), so that moving to a native API later needs no code change.
  - **What decided it.** The step that matters most for a shop is a person agreeing before an order or a price change takes effect. LangGraph's `interrupt` and checkpointer do exactly that, and the approval flow added on 2026-12-04 uses them. The project brief also named LangGraph.
  - **What this comparison is worth.** It is a paper comparison. A fair test would build the same ordering question in one of the alternatives and compare the code and the traces.

## 2026-12-03: Model access: SubAPI local gateway, configured through `.env`

- **Options:** a metered provider API key; SubAPI (the bootcamp's local gateway, https://github.com/arjun-techjays/subAPI).
- **Trade-offs:** SubAPI exposes an OpenAI-compatible endpoint backed by the logged-in Claude Code CLI, so development costs no API money. The costs: the gateway must be running, tool calling is emulated through the prompt (arguments are not validated against the schema), parameters like `temperature` and `max_tokens` are rejected, and each call carries about 1,600 tokens of overhead and takes a few seconds.
- **Decision:** SubAPI for development, with `MODEL`, `OPENAI_BASE_URL` and `OPENAI_API_KEY` in `.env` and `init_chat_model` reading `MODEL`. Moving to a real provider is a `.env` change, not a code change. Because the gateway does not validate tool arguments, every tool validates its own inputs.

## 2026-12-03: Storage: SQLite

- **Options:** CSV/JSON files, SQLite, Postgres.
- **Trade-offs:** Flat files are simplest but give the agent no way to ask ad-hoc questions. Postgres is realistic but needs a server, which breaks "works from a fresh clone". SQLite is one file, ships with Python, and supports real SQL and read-only connections.
- **Decision:** SQLite at `data/shop.db`, rebuilt by `data/seed.py`. Supplier data stays in `data/suppliers.json` because it stands in for an external supplier system, not the shop's own records.

## 2026-12-03: Mock data with planted problems

- **Options:** random realistic data; a real public dataset; hand-designed data with known problems.
- **Trade-offs:** Random or real data looks convincing but has no known right answer, so an eval cannot say whether the agent was correct. Planted data is artificial but every case has an answer decided in advance.
- **Decision:** About 15 products with six planted situations (milk, rice, sugar, yogurt batch #12, bread batch #4, pasta), listed at the top of `data/seed.py`. Dates are relative to today so the data never goes stale, and the random noise uses a fixed seed so every eval run sees the same numbers. Sugar sales are a fixed pattern, not random, so the promo and non-promo averages are exact (3.0 and 1.5 kg/day).

## 2026-12-03: Tools: specific tools plus one read-only SQL tool

- **Options:** (a) one `query_db` tool and let the model write all the SQL; (b) only specific tools; (c) specific tools for the two main jobs plus a read-only `query_db` for everything else.
- **Trade-offs:** (a) is the least code but the model must get joins, date filters and promo exclusion right every time, and the trace shows SQL strings that a manager cannot review. (b) is the most reliable but cannot answer anything not planned for. (c) costs more code and a longer tool list in every prompt.
- **Decision:** (c). Seven specific tools carry the two jobs; `query_db` covers odd questions ("which category has the most products?"). `query_db` is safe in two independent ways: the connection is opened with SQLite `mode=ro`, and the tool rejects anything that is not a single `SELECT`. Results are capped at 50 rows.

## 2026-12-03: Arithmetic lives in the tools, not in the model

- **Options:** return raw rows and let the model compute averages, days of cover and shortfalls; or compute them in Python and return the answer.
- **Trade-offs:** Letting the model compute means fewer tool fields but unreliable arithmetic and numbers in the answer that cannot be traced to a tool result. Computing in tools makes the tools more opinionated (for example "normal demand = 28-day average of non-promo days").
- **Decision:** Tools compute. `get_stock` returns `days_of_stock_left`, `forecast_demand` returns the `shortfall`, `get_expiring_batches` returns `expected_unsold` and a `waste_risk` flag (oldest batch sells first). The model compares and decides; it does not multiply. This also cut the number of steps: one `get_stock()` call shows every item's cover.

## 2026-12-03: Drafts, not real actions

- **Options:** let the agent place orders and change prices; or write draft files for the manager to approve.
- **Trade-offs:** Real actions would be a more impressive demo but a wrong order costs money and a wrong discount loses margin. Drafts add a manual step.
- **Decision:** The agent only writes JSON drafts to `drafts/`. No tool can modify stock, sales or prices. The write tools also enforce the business rules themselves: `create_po_draft` rejects out-of-stock suppliers and quantities under the minimum order, and `create_promo_draft` rejects a batch that is expected to sell out anyway. The prompt asks the model to follow these rules; the tools make sure a mistake cannot turn into a draft. Human approval with a LangGraph `interrupt` is left for Week 2 (marked `TODO(Week 2)`).
- **Update 2026-12-04:** human approval is now built, and an approved promo is written to the database. See "Human approval with LangGraph `interrupt`" below. Without approval, the agent still only writes drafts.

## 2026-12-03: Trace format: one JSONL file per run

- **Options:** LangSmith or another hosted tracer; a single JSON document per run; JSON lines appended as the run happens.
- **Trade-offs:** A hosted tracer has the best UI but needs another account and key, and the evaluator would not see it in the repo. A single JSON document is only written at the end, so a crash loses the trace. JSONL is plain text, survives a crash mid-run, and is easy to read with any tool.
- **Decision:** `traces/run_<timestamp>.jsonl` with four event types (`run_start`, `model_call`, `tool_call`, `run_end`). A LangChain callback handler feeds it in the agent; the raw loop calls the same writer directly, so both produce the same format. Tool results are stored as a 300-character preview to keep files small. The writer uses a lock because LangGraph runs parallel tool calls on several threads (found on the first live run, where two steps got the same number).

## 2026-12-03: Step limit

- **Options:** no limit; a limit on tool calls; LangGraph's `recursion_limit`.
- **Decision:** `recursion_limit` from `MAX_STEPS` in `.env` (default 25 graph steps; one step is a model call or one round of tool calls). Hitting it raises `GraphRecursionError`, which `run_agent` catches and turns into a plain "I stopped at the step limit" answer with status `step_limit`. A normal ordering question uses about 9 graph steps, so 25 leaves room without allowing a runaway loop.

## 2026-12-03: Eval approach: deterministic checks on answer, trace and drafts

- **Options:** read the answers by hand; an LLM judge; deterministic checks.
- **Trade-offs:** Hand-reading does not scale and is not repeatable. An LLM judge can assess quality but costs more calls, is itself non-deterministic, and needs its own validation. Deterministic checks are crude (keywords, which tools ran, what the drafts contain) but are free, fast and unambiguous.
- **Decision:** 15 cases in `evals/cases.yaml` with keyword, tool and draft checks, plus `db_unchanged` (file hash before and after) for the "must not write" cases. The runner re-seeds the database and clears `drafts/` before each case so every case starts from the same state. Checks target behaviour that matters (was BulkBazaar used, was bread left alone) and avoid exact wording or exact quantities, which vary between runs. An LLM judge for answer quality is a candidate for Week 3.

## 2026-12-03: Fixes from the first live runs and the first eval run

- **Trace steps had duplicate numbers; `get_stock` args logged as `{"input": "{}"}`.** Seen in the first live run. Cause: parallel tool calls run on threads and raced on the step counter; and an empty args dict is falsy, so the handler fell back to the raw input string. Changed: a lock in `TraceWriter`, and an `is not None` test in `on_tool_start`.
- **The answer showed prices with a `$` sign.** The data has no currency. Changed: one line in the prompt ("Prices in the data have no currency").
- **Risk that "what's low on stock?" would create purchase orders.** Changed before the eval run: the prompt now separates informational questions (answer only) from action questions (write drafts). The `low_stock_basic` case checks it.
- **First eval run crashed on case 2 with `PermissionError` on `data/shop.db`.** Not an agent failure: the tools never closed their SQLite connections, and Windows will not delete a file that is still open, so the re-seed between cases failed. Changed: `safe_tool` now closes the connections a tool opened when it returns.
- **Second eval run: 15/15 passed** (329 s, about 359k tokens). No case needed a prompt or tool change after that. This is a single run, so it shows the happy path works, not that it is stable; repeated runs are a Week 3 topic.

## 2026-12-03: Web UI: Streamlit, as a thin layer over `run_agent`

- **Options:** CLI only; Streamlit; a hand-built page (FastAPI plus HTML/JavaScript); Gradio.
- **Trade-offs:** The brief only asked for a CLI, but the user is a non-technical manager, and a terminal is the wrong tool for them. A hand-built page gives full control over the look but means an API layer, streaming and front-end code, which is a second project. Streamlit is one Python file with no HTML, at the cost of its fixed look and its "re-run the whole script on every click" model. Gradio is similar but aimed at chat demos; this page also needs tables and expandable drafts.
- **Decision:** Streamlit, in `app.py`. It calls the same `run_agent` as the CLI and the evals, so there is one agent and three ways in. The agent runs on a background thread and sends trace events through a queue, because LangChain callbacks fire on worker threads and Streamlit can only draw from its own script thread. To support that, `TraceWriter` gained an optional `on_event` hook. Tested in Chrome: ordering, waste, a typed refusal, and the step limit set to 3.

## 2026-12-04: The expiry date counts as a selling day

- **What happened:** In a waste answer the agent itself warned that its promo drafts ended the day before each batch expired. Cause: the tools treated the expiry date as the first day a batch could not be sold, so a batch expiring tomorrow had one selling day and a one-day promo. A batch expiring today was still counted as selling today, so the rule was also inconsistent.
- **Options:** Keep the rule and tell the model not to mention it; or count the expiry date as the last selling day everywhere.
- **Decision:** The expiry date is the last selling day. `_batch_outlook` uses `days_until_expiry + 1` selling days and returns it as `selling_days_left`; `create_promo_draft` allows a promo that long, so it ends on the expiry date. The prompt says to run the promo through the expiry date.
- **Effect:** Yogurt batch #12 now has 3 selling days, so about 18 of 30 cups would be unsold (was 22). The other planted scenarios are unchanged. Evals rerun: 15/15 passed (332 s, about 326k tokens); the yogurt draft now runs through the expiry date.
- **Related fix:** a line in `query_db`'s description says the sales table ends yesterday, after an ad-hoc test counted today (no sales yet) as one of "the last 14 days".
- **UI changes:** the app became four pages (Ask the agent, Needs attention, Shop data, Settings), and a "Prepare purchase order drafts" or "Prepare discount drafts" button appears under an answer that fits it and has no such drafts yet.

## 2026-12-04: Human approval with LangGraph `interrupt`

- **Why:** The flow stopped at a draft file, so nothing followed from the agent's advice, and the agent could not react to a "no". This is also the feature LangGraph was chosen for.
- **Options:**
  1. Approve / Reject buttons on the saved drafts, handled by the page with no agent involved.
  2. LangChain's ready-made human-in-the-loop middleware, which pauses before a named tool runs.
  3. Call `interrupt()` inside the draft tool, after it has checked the request.
- **Trade-offs:** Option 1 is the least code, but the agent never learns the decision, so it cannot revise. Option 2 pauses before the tool has run, so the manager would see the model's raw arguments (no total, no delivery date, no promo price) and could approve something the tool then refuses, such as a quantity under the supplier minimum. Option 3 shows the manager a checked proposal with the computed numbers, at the cost of splitting each draft tool in two.
- **Decision:** Option 3. `tools.py` now has `build_po_draft` / `build_promo_draft` (check and compute, write nothing) and `save_draft` (write the file as draft, approved or rejected). `agent.py` wraps the two draft tools so that `interrupt()` sits between those steps, and adds an in-memory checkpointer. `run_agent(approval=True)` can return `waiting_approval`; `resume_agent(run_id, decisions)` continues. Approval is off by default so the CLI and the existing evals behave as before, and on by default in the web page.
- **What approval does:** an approved promo is inserted into the `promos` table (the only database write in the project, reachable only through a decision passed to `resume_agent`); an approved purchase order is only marked approved, because there is no supplier system. A rejection goes back to the model with the manager's note.
- **Things that needed care:** LangGraph reruns the tool from the top on resume, so everything before `interrupt()` must be free of side effects; that is the reason for the build/save split. The pause reaches the tracing callback as a tool "error", so the handler records it as an `approval_request` event. The run's clock stops while it waits, so latency is the agent's working time. Several proposals in one step each pause separately and are resumed together by id. `get_expiring_batches` now reports a promo that is already running, and a second promo for the same item is refused.
- **Findings before the question:** the first version paused with only the proposals on screen, and the full answer came after the decision. The user asked to read the full picture first. Now, at the first pause, one extra model call writes the findings from the messages so far (the paused tool request is left out, because it has no result yet). It costs one more call per approval run.
- **Empty replies:** one run in the page ended with a blank answer and no proposal; the model had returned an empty message. It did not happen again in four repeats. `_advance` now asks the model once more after an empty reply and returns a clear error if the second is empty too. Checked with a fake model, since it cannot be triggered on demand.
- **One button per proposal, no form:** the first page put all proposals in one form with Approve / Reject radio buttons and a note box each. Pressing Enter in a note box submitted the whole form, so a note typed on one order approved every other order, and an approval that carried a note made the model propose the item a second time. Now each proposal has its own "Approve as shown" and "Reject" buttons, the agent continues when all are decided, a note is only sent with a rejection, and an approved result tells the model the item is final.
- **Tested:** in the terminal and in Chrome. Ordering question: four purchase orders paused together; rice rejected with "Order 60 kg instead."; the agent came back with a 60 kg proposal, which was approved. Waste question: the yogurt promo was approved, appeared in the `promos` table and showed as "30% until 12-06" on the Needs attention page. Two eval cases cover it: `approve_promo` and `reject_po`.

---

## What was tedious in the raw loop

Written after building `raw_loop/raw_agent.py` (about 100 lines, two tools).

- **Tool schemas by hand.** Each tool needs a JSON schema typed out separately from the Python function. Nothing checks that the two agree: rename a parameter in the function and the schema silently goes stale. With eight tools this would be eight chances to drift.
- **Message history bookkeeping.** After every model reply the assistant message has to be rebuilt and appended with its `tool_calls`, and every tool result appended with the matching `tool_call_id`. Get the order or an id wrong and the API rejects the next call.
- **Dispatch and argument parsing.** Arguments arrive as a JSON string. The loop has to parse it, look the function up by name, and handle a wrong name or broken JSON without crashing.
- **Stop conditions.** Two had to be written and tested: "no tool calls means final answer" and the `MAX_STEPS` cut-off. It is easy to forget the second.
- **Token and latency tracking.** Timing every call and reading `usage` off every response is repetitive, and it has to be repeated at each call site.
- **Still missing from the raw loop:** retries with backoff, parallel tool execution, streaming, and any way to pause for human approval. Each would be more hand-written code.

Reading the raw loop was the first time I understood what an agent really is: a while-loop that calls the model, runs the tools it asks for, adds the results to a list, and calls the model again. The part I found most tedious was the tool descriptions. Each tool needs about fifteen lines of JSON that repeat what the Python function already says, and if I rename one argument in the function and forget the JSON, the model keeps sending the old name. The second was the message list: every tool result has to carry the id of the request it answers, and one wrong id makes the next model call fail. With two tools this was fine. With eight tools I would not want to maintain it by hand.

## Friday reflection: what LangGraph made easy / what got in the way

- **The loop itself.** `create_agent` replaced the whole hand-written loop with one line. Tool descriptions are built from the function's type hints and docstring, so they cannot drift from the code.
- **Parallel tool calls.** In the ordering question the model asks for six supplier lookups at once, and the framework runs them together and matches each result to its request.
- **Human approval.** This is where the framework earned its place. `interrupt()` pauses the run inside the draft tool, a checkpointer keeps the paused run, and `Command(resume=...)` continues it with the manager's decision. Writing that by hand would have been hard.
- **Tracing.** One callback class sees every model call and tool call, so the trace code is separate from the agent code.
