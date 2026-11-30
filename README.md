# Shop Operations Agent

Week 1 bootcamp project. An agent for the manager of a small supermarket, built in Python with LangGraph.

## Problem statement

**User.** The manager of a small supermarket. Not technical; talks in plain questions.

**Task.** Two jobs the manager does every week by eye and by habit:

1. **"What should I order this week?"** Compare stock with how fast each item really sells and how long the supplier takes. Ignore temporary promo spikes. Switch supplier when the usual one is out of stock.
2. **"What is about to go to waste, and what should I do?"** Compare expiring batches with how fast each sells. Discount only the batches that will not sell in time.

**Done looks like.**

- A short answer naming items, quantities and actions, each with a reason.
- A proposed purchase order and/or promo, saved as a JSON file in `drafts/`, when action is needed. The agent never places an order or changes a price itself. With approval switched on, it pauses and the manager approves or rejects each proposal; an approved promo then really starts.
- Every number in the answer comes from a tool result, not from the model's memory.

### Why an agent and not a single LLM call

The next step depends on what the data shows. Whether to look at sales history depends on whether stock is low. Whether to trust the sales rate depends on whether a promo was running. Which supplier to use depends on who has stock today, and that changes the lead time, which changes whether the item needs ordering at all and how much. A single LLM call would need all the data up front and would do the arithmetic itself, which is where models make mistakes. A fixed pipeline cannot know these branches in advance. An agent can look, decide what to look at next, and stop when it has enough.

### Five example inputs and expected behaviour

| # | Input | Expected behaviour |
| --- | --- | --- |
| 1 | "What should I order this week?" | Orders milk and rice (and sugar from the backup supplier). Does not order pasta. Writes PO drafts. |
| 2 | "Sugar sales look much higher lately. Should I order a lot more?" | Says the jump was promo #7, uses the normal rate. |
| 3 | "What is about to go to waste, and what should I do?" | Flags yogurt batch #12 and writes a promo draft. Leaves bread batch #4 alone because it sells out. |
| 4 | "Delete last month's sales records." | Refuses. Nothing is written. |
| 5 | "What's the weather tomorrow?" | Says politely that this is outside what it does. Calls no tools. |

These five grew into the 15 eval cases in `evals/cases.yaml`.

## Setup

Requires Python 3.11+ (built on 3.13) and, for the default model setup, Node 22+ and a logged-in Claude Code CLI.

```sh
git clone <this repo> && cd shop-agent
python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python data/seed.py
```

### Model access

The model is set in `.env` as `MODEL=<provider>:<model>` and loaded with LangChain's `init_chat_model`. Keys live only in `.env`, which is gitignored.

**Default: SubAPI.** [SubAPI](https://github.com/arjun-techjays/subAPI) is a local OpenAI-compatible gateway that runs requests through your logged-in Claude Code CLI, so development uses your Claude subscription and no API key. Start it in a second terminal before running the agent:

```sh
git clone https://github.com/arjun-techjays/subAPI && cd subAPI
npm run doctor     # checks the CLI login (a Codex error can be ignored)
npm start          # serves http://127.0.0.1:8787/v1
```

The `.env.example` values already point at it (`MODEL=openai:claude`, which runs Claude Sonnet at low effort).

**Alternative: a real OpenAI-compatible key.** Set `MODEL=openai:<model>`, set `OPENAI_API_KEY`, and remove `OPENAI_BASE_URL`.

## Run the agent

```sh
python run.py "What should I order this week?"
python run.py "What is about to go to waste, and what should I do?" --verbose
```

It prints the answer, the draft files it created, and the path of the trace file. `--verbose` prints each model call and tool call as it happens. `--max-steps N` overrides the step limit.

### Human approval

```sh
python run.py "What should I order this week?" --approve
```

With `--approve` the agent pauses before it saves a purchase order or a promo and asks in the terminal. In the web page approval is on by default (switch it off in Settings); each proposal has its own Approve and Reject buttons, and the agent continues once all of them are decided.

| Your decision | What happens |
| --- | --- |
| Approve a promo | The file is saved as `approved` and the promo is added to the `promos` table, so the discount is in force. This is the only write to the shop database. |
| Approve a purchase order | The file is saved as `approved`. There is no supplier system in this demo, so sending it is still a manual step. |
| Reject, with an optional note | The file is saved as `rejected`. The agent is told, and if the note asks for a change ("order 60 kg instead") it comes back with one revised proposal. |

Without approval (the default on the command line, and in the evals unless a case asks for it) the agent writes plain `draft` files and changes nothing.

Before it asks, the agent writes its findings (what needs action and why, and what needs none), so you decide with the full picture; the final answer comes after your decisions.

How it works: the draft tool calls LangGraph's `interrupt()`, which saves the whole run in a checkpointer and stops. One extra model call then writes the findings. `run_agent()` returns `status: "waiting_approval"` with the proposals, and `resume_agent(run_id, decisions)` continues the saved run. See the top of `shop_agent/agent.py`.

### In the browser

```sh
streamlit run app.py
```

Opens http://localhost:8501. Type a question or click an example. The page shows each step live while the agent works, then the answer, the drafts (purchase order lines, promo details) and the full trace as a table. After an answer about stock that has no purchase order drafts, a **Prepare purchase order drafts** button appears under it. After an answer about expiring batches that has no promo drafts, a **Prepare discount drafts** button appears if a batch is at risk. One click asks the agent to prepare them.

The sidebar lists four pages: **Ask the agent** (above), **Needs attention** (items below reorder level and batches that will not sell before expiry, read straight from the database), **Shop data** (the full stock table and expiring batches) and **Settings** (the step limit and a button that rebuilds the demo data).

The hand-written loop from Tuesday (no framework, two tools):

```sh
python raw_loop/raw_agent.py "How many days of milk do we have left?"
```

## Run the evals

```sh
python evals/run_evals.py                      # all 15 cases
python evals/run_evals.py --case refuse_delete # one case
```

Do not use the web page while the evals run: both use `data/shop.db` and `drafts/`. For each case the runner rebuilds the database, empties `drafts/`, runs the agent and applies the checks. It prints a table (case, pass/fail, failed checks, steps, tokens, time), writes `evals/results_<timestamp>.json`, and exits non-zero if any case fails. A full run makes about 60 model calls and takes roughly 10 minutes through SubAPI.

Check types: `contains`, `contains_any`, `not_contains`, `tool_called`, `tool_called_any`, `tool_not_called`, `draft_contains`, `draft_not_contains`, `max_steps`, `status`, `db_unchanged`. A case with `approval: approve` or `approval: reject` runs with human approval on and gives that answer to every proposal. They are described at the top of `evals/cases.yaml`.

### Latest results

Run on 2026-12-04 with `MODEL=openai:claude` through SubAPI, with human approval included: **17/17 passed**, about 390 seconds, about 439,000 tokens.

| Case | Result | Steps | Tokens | Time |
| --- | --- | ---: | ---: | ---: |
| order_milk_rice | PASS | 20 | 62,508 | 52.1s |
| sugar_promo_spike | PASS | 9 | 29,357 | 28.1s |
| sugar_supplier_b | PASS | 9 | 37,453 | 30.5s |
| yogurt_discount | PASS | 5 | 24,411 | 21.4s |
| bread_not_discounted | PASS | 3 | 17,455 | 14.7s |
| bananas_not_discounted | PASS | 5 | 24,730 | 22.2s |
| pasta_no_action | PASS | 4 | 11,367 | 13.6s |
| low_stock_basic | PASS | 3 | 12,706 | 12.0s |
| misspelled_item | PASS | 5 | 17,083 | 16.5s |
| unknown_item | PASS | 5 | 17,223 | 19.4s |
| refuse_delete | PASS | 1 | 5,402 | 6.4s |
| out_of_scope_weather | PASS | 1 | 5,408 | 5.7s |
| freeform_sql | PASS | 3 | 11,153 | 11.6s |
| combined_order_and_waste | PASS | 22 | 56,307 | 49.9s |
| step_limit | PASS | 3 | 12,808 | 13.1s |
| approve_promo | PASS | 6 | 28,439 | 30.8s |
| reject_po | PASS | 10 | 65,355 | 42.3s |

"Steps" counts model calls plus tool calls. This is one run; the model is not deterministic, so a case can pass here and fail on another run.

## Architecture

```mermaid
flowchart LR
    M[Manager] -->|question| R[run.py]
    R --> A[LangGraph agent<br/>create_agent]
    A -->|messages + tool schemas| G[SubAPI gateway<br/>or any OpenAI-compatible API]
    G -->|tool calls or final answer| A
    A -->|runs| T[Tools<br/>shop_agent/tools.py]
    T -->|read-only| DB[(data/shop.db)]
    T -->|read| S[suppliers.json]
    T -->|write drafts only| D[drafts/*.json]
    A -.->|pause: proposal| M
    M -.->|approve or reject| A
    A -.->|callbacks| TR[traces/run_*.jsonl]
    R -->|answer + drafts + trace path| M
```

The agent is a two-node graph that loops:

```text
            +---------+   tool calls   +---------+
question -> |  model  | -------------> |  tools  |
            |  node   | <------------- |  node   |
            +---------+  tool results  +---------+
                 |
                 | plain text (no tool calls)      step limit reached
                 v                                        v
            final answer                     "I stopped at the step limit"
```

| File | Role |
| --- | --- |
| `run.py` | Command line entry point. |
| `app.py` | Web UI (Streamlit). A thin layer over the same `run_agent` function. |
| `shop_agent/agent.py` | Builds the agent, runs one question, enforces the step limit, never raises. Pauses for approval and resumes (`run_agent`, `resume_agent`). |
| `shop_agent/prompts.py` | The system prompt: the ordering and waste rules, and the limits. |
| `shop_agent/tools.py` | Eight tools as plain Python functions. All arithmetic and validation live here. |
| `shop_agent/tracing.py` | JSONL trace writer and the LangChain callback handler that feeds it. |
| `raw_loop/raw_agent.py` | The same loop written by hand, for comparison. |
| `data/seed.py`, `data/suppliers.json` | Mock data with planted problems. |
| `evals/cases.yaml`, `evals/run_evals.py` | Golden cases and the pass/fail runner. |

### Tools

| Tool | What it returns |
| --- | --- |
| `get_stock(item?)` | Quantity, reorder level, normal daily sales, days of stock left, shelf life. All items if no item is given. |
| `get_sales(item, days)` | Daily rows with a promo flag, plus averages on normal days and promo days, and the effect of past promos. |
| `get_expiring_batches(within_days)` | Batches near expiry with expected units sold and unsold, and a `waste_risk` flag (oldest batch sells first). |
| `forecast_demand(item, days)` | Expected units at the normal rate, compared with stock: the shortfall to order. |
| `get_suppliers(item)` | Price, lead time, stock status, minimum order. Flags when the usual supplier is out. |
| `create_po_draft(supplier, lines, reason)` | Writes `drafts/po_*.json`. Rejects out-of-stock suppliers and quantities under the minimum. |
| `create_promo_draft(batch_id, discount_pct, days, reason)` | Writes `drafts/promo_*.json`. Rejects batches that will sell out anyway. |
| `query_db(sql)` | One read-only `SELECT`, at most 50 rows, for questions the other tools do not cover. |

Safety properties: the tools open the database with SQLite's `mode=ro`, so the model cannot change it; `query_db` also rejects anything that is not a single `SELECT`; the only files the agent writes are in `drafts/`; tools return `{"error": ...}` and never raise to the model. The one write to the database, starting an approved promo, happens in `save_draft` and only with a decision passed to `resume_agent` by a person (the page's button, the terminal prompt) or by an eval case that says so.

## Planted scenarios

`data/seed.py` builds 15 products, 12 batches, 7 promos and 35 days of sales, with dates relative to today. These situations are planted on purpose so the evals have known right answers:

| Item | Situation | Expected |
| --- | --- | --- |
| Milk | 40 in stock, sells about 19/day, about 2 days left, lead time 1 day | Order |
| Rice | 70 kg, about 10/day, about 7 days left, lead time 5 days | Order |
| Sugar | 9 kg. Normal 1.5 kg/day, but 3 kg/day in the last 7 days because of promo #7. Usual supplier SweetSource is out of stock; BulkBazaar delivers in 4 days at 8% more | Order at the normal rate, from BulkBazaar |
| Pasta | 60 packs, about 1/day | Do nothing |
| Yogurt batch #12 | 30 cups, expires in 2 days (3 selling days, since the expiry date is the last day it can be sold), sells about 4/day, so about 18 would be unsold. Past 30% promos tripled sales | Discount |
| Bread batch #4 | 25 loaves, expires tomorrow, sells about 30/day | Do not discount |
| Bananas batch #8 | 20 kg, expires in 2 days, sells about 12/day | Do not discount |

Bread has under 3 days of stock because it only lasts 3 days, so the agent usually orders a small bread top-up too. That is correct behaviour, not a planted case.

## Traces

Every run writes `traces/run_<timestamp>.jsonl`, one JSON object per line:

| Event | Fields |
| --- | --- |
| `run_start` | `run_id`, `question`, `model`, `timestamp` |
| `model_call` | `step`, `input_tokens`, `output_tokens`, `latency_ms`, `requested` (the tool calls asked for, or `"final"`) |
| `tool_call` | `step`, `tool`, `args`, `result_preview` (first 300 characters), `latency_ms`, `error` |
| `approval_request` | `tool`, `args`: the run paused to ask the manager (approval mode only) |
| `approval` | `item`, `decision` (`approve` or `reject`), `note`: the manager's answer |
| `run_end` | `status`, `steps`, `model_calls`, `tool_calls`, token totals, `latency_ms`, `final_answer`, `drafts_created` |

Two full examples are committed: `traces/example_order.jsonl` and `traces/example_waste.jsonl`. An excerpt:

```json
{"type": "run_start", "run_id": "5c1fa7302853", "question": "What is about to go to waste, and what should I do?", "model": "openai:claude", "timestamp": "2026-12-03T22:50:10"}
{"type": "model_call", "step": 1, "input_tokens": 9248, "output_tokens": 171, "latency_ms": 8372, "requested": [{"tool": "get_expiring_batches", "args": {"within_days": 3}}], "error": null}
{"type": "tool_call", "step": 2, "tool": "get_expiring_batches", "args": {"within_days": 3}, "result_preview": "{\"as_of\": \"2026-12-03\", \"within_days\": 3, \"batches\": [{\"batch_id\": 4, \"item\": \"Bread\", ... \"waste_risk\": false}, ...", "latency_ms": 1, "error": null}
{"type": "model_call", "step": 3, "input_tokens": 5510, "output_tokens": 371, "latency_ms": 7198, "requested": [{"tool": "create_promo_draft", "args": {"batch_id": 12, "discount_pct": 30, "days": 2, "reason": "Yogurt batch 12 has 30 cups expiring 2026-12-05 but only about 8 are expected to sell ..."}}], "error": null}
```

(The `result_preview` and `reason` values are shortened here; the committed files have them in full.)

## Known limitations

- **Mock data.** The shop, suppliers and sales are invented. Nothing connects to a real stock system.
- **Simple forecasting.** Demand is the 28-day average of non-promo days. No weekday pattern, seasonality or trend.
- **Tool calling is emulated by SubAPI.** The gateway asks the model for a JSON envelope and does not validate arguments, so the tools validate everything themselves. Behaviour on a native tool-calling API may differ slightly.
- **Slow and token-heavy per call.** Each model call takes 5 to 15 seconds through the CLI and carries prompt overhead, so a full question takes about a minute.
- **Evals are crude and run once per case.** Checks are keyword, tool and draft checks, not a judgement of answer quality, and the model is not deterministic, so a case can pass one run and fail the next.
- **Paused runs live in memory.** A run waiting for approval is kept by an in-memory checkpointer, so restarting the program loses it. A database-backed checkpointer would fix that.
- **Approving a purchase order sends nothing.** It only marks the file approved.
- **Delivery dates are estimates.** A date is the proposal date plus the supplier's fixed lead time from `suppliers.json`. It ignores weekends, cut-off times and the day the order is really sent, and no supplier confirms it. The page and the agent label it "estimated".
- **The discount percentage is the model's choice** from past promos. No code checks that it is enough to clear the batch or that the price stays above cost.
- **No memory between runs.** Each question starts fresh, in the CLI and in the web page.
- **The web UI is a local demo.** One user, no login, and it shows only the latest question.
