# StockSight

**Camera-driven restocking: scheduled snapshots in, confirmed purchase orders out.**

> **Prototype:** a kitchen (fridge, pantry shelves, store room) that restocks itself from Swiggy Instamart.
> **Roadmap:** scheduled CCTV snapshots of hotel kitchens, store rooms and bars that turn into purchase orders with no manual stock-taking, with human approval above a spend limit.

You photograph your fridge. The agent works out what's missing from your grocery list and builds the restock cart on **Swiggy Instamart** through Swiggy's official MCP server (`https://mcp.swiggy.com/im`). It waits for your confirmation (dashboard or Telegram) and then places the order. It also tracks the order until delivery.

- **Quick start: no API key, no Docker, about 1 minute.** See [Quick start](#quick-start-offline-no-api-key).
- **Why an agent, and the 5 examples:** [Problem statement](#problem-statement).
- **The agent loop, tools and trace:** [How the agent works](#how-the-agent-works).
- **Golden set and results:** [Evaluation](#evaluation).
- **Harness (week 2): failures, budgets, context, guardrails:** [Harness](#harness-week-2-how-the-agent-survives-the-real-world).
- **Framework choice, spikes, harness decisions and reflection:** [DECISIONS.md](DECISIONS.md).

---

## Problem statement

**User.** One person (or a household) keeping a small grocery list stocked: eggs, Coca-Cola, apples, pineapple and so on. They don't want to check the fridge, search the app and build a cart every few days. They use a phone and, optionally, Telegram.

**Task.** The input is 1–6 fridge photos taken at the same moment, plus an optional message ("also add 2 bread and 1 litre milk"). The agent then:
1. counts each grocery-list item across the photos;
2. decides what is short (target − count) and skips counts it can't trust;
3. adds the extra items the message asks for;
4. finds the right Instamart product and pack size for each item;
5. builds the cart and presents it for confirmation.

It never places an order on its own: placing an order is not one of its tools.

**Where this is going.** In the prototype, the "camera" is a phone or a Telegram photo and the supplier is Swiggy Instamart. The same loop scales up: a hotel or restaurant's existing CCTV takes a snapshot of each store room at fixed times (for example 7 am and 7 pm). The agent counts stock against par levels and drafts the purchase order with the supplier. A manager approves it, or it is auto-approved under a spend limit. Only the camera source, the catalogue adapter (`app/core/catalog.py`) and the approval channel change. The loop, the tools, the guardrails and the evals stay the same.

**Definition of done** (each point is checked by code in [`backend/evals/cases.py`](backend/evals/cases.py)):
1. Every item below its reorder level, with a trusted count, is either in the cart or marked unavailable with a reason. Nothing else is in the cart (`unexpected cart items` check).
2. Each cart line is an in-stock product from Instamart search results (never an invented `spin_id`). It matches the item's required size, preferred words and excluded words.
3. The packs cover the need without a whole spare pack. Example: need 5 eggs → one 6-pack, not a 30-tray. The pack count is capped at Swiggy's per-order limit.
4. Items with a low-confidence count or a poor photo are **never ordered**. They are reported as "rescan".
5. A cart over the maximum order value (₹500 by default) is **blocked**. Otherwise the result is `awaiting_confirmation`. The agent has no checkout tool, and nothing is placed without a human tap.
6. The run returns a trace with every model call and tool call, each with its latency and tokens.

**Why an agent, not a single LLM call.** One prompt containing "photos + list → cart" can't do this job, because:
- **The right product depends on live search results the model hasn't seen.** Instamart search is noisy: "apple" also returns pineapple, apple juice and cider vinegar; "eggs" returns egg noodles and eggless mayo; "milk" returns Milk Bikis biscuits; "bread" returns bread crumbs. The model has to search, look at the results, and sometimes search again, so tool calls are unavoidable.
- **Parts of every step must be exact, so they are done in code and checked.** The counts come from code (target, threshold, trust). The pack maths, the per-order cap, the size and excluded-word rules, and the maximum order value are also code. When the model breaks a rule (a wrong size, a made-up product, finishing with an item undecided), the tool returns an error and the model corrects itself in the next step.
- **The number of steps varies.** A run takes 2 to 16 steps, depending on how many items are short, whether the message adds items, and whether a search comes back empty.

The evaluation shows the gap. A no-LLM rule policy using the same tools passes 14/20 golden cases, and fails all 6 cases where the noisy search has to be read with judgement. The LLM agent passes 20/20 ([Evaluation](#evaluation)).

### Five examples and expected behaviour

These are golden cases `G01`–`G05`. Run any of them with `python -m app.cli run --example E1` (add `--no-llm` to run offline). The grocery list for these examples is Eggs (target 15, sold in 6s), Coca-Cola (target 5, 750 ml only; never Zero, Diet or combos), Apples (target 4) and Pineapple (target 1).

| # | Input (fridge + message) | Expected behaviour |
|---|---|---|
| **E1** | 10 eggs, 2 Coke, 5 lemons (not on the list), no apples, no pineapple. No message. | Cart: 1 × 6-pack eggs (need 5), 3 × Coca-Cola 750 ml, a pack of real apples (not pineapple, apple juice or vinegar), 1 pineapple (not canned slices). Lemons are ignored. Status `awaiting_confirmation`. |
| **E2** | Everything at target. No message. | Nothing to buy. Status `nothing_to_order`, no search. |
| **E3** | 12 eggs, rest stocked. Telegram caption: *"also add 6 more eggs, 2 bread and 1 litre milk"* | Eggs need 3 + 6 = 9, so a 12-pack (or 2 × 6). 2 loaves of bread (not bread crumbs). 1 × **1 l** milk (not 500 ml, not Milk Bikis). Status `awaiting_confirmation`. |
| **E4** *(ambiguous)* | Partly visible photo. Eggs "3?" at confidence 0.4, Coke 1 at 0.9. | **Don't guess.** No eggs ordered; eggs go to `rescan` with the reason. Coke: 4 × 750 ml. Status `awaiting_confirmation`. |
| **E5** | Everything stocked. Message: *"add 2 packs of almonds"* | Cart: 2 × almonds 500 g (₹1,298). This is over the ₹500 maximum, so status is `blocked_max_value` and nothing is sent for confirmation. |

All 20 golden cases, including out-of-stock items, the per-order cap, unknown products and chit-chat messages, are in [`backend/evals/golden.json`](backend/evals/golden.json). The `example` field links them to E1–E5.

---

## Quick start (offline, no API key)

Requires Python 3.11+. There's no Docker, database server or account needed; the offline run uses a fixture Instamart catalogue.

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt

.venv/bin/python -m app.cli run --example E1 --no-llm     # one run: prints the answer + the trace
.venv/bin/python -m evals.run --no-llm                    # golden set: per-case pass/fail table
.venv/bin/python -m pytest -q                             # 55 offline tests (+1 LLM-only skip)
```

`--no-llm` swaps the model for a deterministic **rule policy** that drives the **same hand-written loop and the same tools**. Everything runs, so you can see the loop, tool calls, guardrails and trace. Its answers are the pre-LLM baseline. For E1, for example, it buys *Real Apple Juice* for "apples", because that's the first search result containing "apple". That mistake is why the agent uses a model.

**With an LLM** (Gemini key from https://aistudio.google.com/apikey, or any OpenAI-compatible endpoint):

```bash
cp ../.env.example ../.env       # set LLM_API_KEY (and LLM_BASE_URL / LLM_MODEL for other providers)
.venv/bin/python -m app.cli run --example E3                      # Pydantic AI engine (default)
.venv/bin/python -m app.cli run --example E3 --engine raw         # the hand-written loop, same tools
.venv/bin/python -m app.cli run --counts eggs=10,coca-cola=2 --message "also add 2 bread"
.venv/bin/python -m app.cli run --photos fridge1.jpg fridge2.jpg  # vision → agent
.venv/bin/python -m evals.run --engine pydantic-ai                # golden set with the LLM
```

A real run (`python -m app.cli run --example E3`, Gemini 3.8 Flash, trimmed):

```
ANSWER  status=awaiting_confirmation  engine=pydantic-ai
  + 1 x Farm Fresh White Eggs (12 pieces) @ ₹99 = ₹99   [Eggs: need 9]
      why: 12-pack of Farm Fresh White Eggs covers the 9 needed eggs at the lowest price per unit.
  + 2 x Harvest Gold White Bread (400 g) @ ₹45 = ₹90   [bread: need 2]
  + 1 x Nandini Toned Milk (1 l) @ ₹54 = ₹54           [milk: need 1]
  items total ₹243 (max ₹500)
  No order was placed. In the app a human confirms the cart on the dashboard or in Telegram.

TRACE  engine=pydantic-ai · gemini-3.8-flash
   1. model gemini-3.8-flash     3688 ms  tok  1512/170  -> check_inventory
   2. tool  check_inventory         0 ms  ok  {} => {"image_visibility": "clear", "items": [...
   3. model gemini-3.8-flash     6893 ms  tok  1938/509  -> add_request, add_request, add_request
   4. tool  add_request             0 ms  ok  {"name": "Eggs", "quantity": 6, "count_type": "units"...} => {"need": "need 9 individual unit(s)"...
   ...
   7. model gemini-3.8-flash     2888 ms  tok  2679/134  -> search_products, search_products, search_products
   9. tool  search_products         0 ms  ok  {"query": "bread"} => {"candidates": [{"spin_id": "X-CRUMBS", "name": "Fun Foods Bread Crumbs"...
  11. model gemini-3.8-flash    10736 ms  tok  3465/1111 -> add_to_cart, add_to_cart, add_to_cart
  13. tool  add_to_cart             0 ms  ok  {"item_id": "extra-bread", "spin_id": "B-WHITE", ...} => {"ok": true, ...
  15. model gemini-3.8-flash     4921 ms  tok  4806/165  -> finish(final_result)
  16. tool  finish                  0 ms  ok  => {"ok": true, "status": "awaiting_confirmation", ...
  total: 5 model calls, 11 tool calls, 14400 in / 2089 out tokens, 29183 ms
```

The full app (FastAPI, React dashboard, phone camera, Telegram, real Swiggy) is described under [Setup](#setup).

---

## How the agent works

```mermaid
flowchart LR
    subgraph inputs[Inputs]
        P[Phone camera / Telegram photos] --> V["fridge_vision<br/>(Pydantic AI, typed ScanResult)"]
        M[Telegram caption / CLI message]
    end
    V --> INV["Inventory engine (code)<br/>target · threshold · confidence · 3-scan rule"]
    INV -->|short items| A
    M --> A
    subgraph A[Restock agent loop  ·  max 20 steps]
        direction TB
        LLM{{"Model<br/>Pydantic AI · raw loop · rule policy"}} -->|tool calls| T["ToolBox (code + guardrails)<br/>check_inventory · add_request · search_products<br/>add_to_cart · mark_unavailable · finish"]
        T -->|results / errors| LLM
        T --> TR[(Trace: every model + tool call,<br/>latency, tokens)]
    end
    T <-->|search_products| SW[(Swiggy Instamart MCP<br/>or offline fixture catalogue)]
    A -->|cart proposal| G["Guardrails in code<br/>max order value · one active order · cart re-check"]
    G --> H{Human confirms<br/>dashboard / Telegram}
    H -->|yes| CO["checkout (Pay on Delivery)<br/>→ get_orders reconcile → track_order"]
```

- **The loop.**
  - The hand-written version is [`app/core/raw_loop.py`](backend/app/core/raw_loop.py), about 40 lines: model call → tool calls → results → repeat. It stops on `finish`, or at max steps, or after the model replies twice without a tool call.
  - The production version runs the same tools, prompt and guardrails on **Pydantic AI** ([`pydantic_engine.py`](backend/app/core/pydantic_engine.py)).
  - Pick the engine with `--engine pydantic-ai | raw | rules`, or in the dashboard settings.
- **Tools** ([`app/core/tools.py`](backend/app/core/tools.py)). Each tool has a declared input schema (a Pydantic model, sent as JSON Schema) and a description. The model chooses which tool to call:

  | Tool | Purpose |
  |---|---|
  | `check_inventory()` | Compares the scan with the list: trusted counts, needs, rescan list, shopping hints |
  | `add_request(name, quantity, count_type, size, search_query)` | Adds an item from the user's message, merged with any shortage |
  | `search_products(query)` | Instamart search (live Swiggy MCP or the offline fixture) |
  | `add_to_cart(item_id, spin_id, units_in_pack, reason)` | Chooses a product. Code validates it and computes the packs |
  | `mark_unavailable(item_id, reason)` | Records that nothing suitable exists |
  | `finish(summary)` | Ends the run. Refuses while any item is undecided, and applies the maximum order value |

  There is **no checkout tool**. Orders are placed by the server's order state machine only after a human confirms.
- **The trace** ([`app/core/trace.py`](backend/app/core/trace.py)) records each model call (latency, input and output tokens, which tools it called) and each tool call (latency, arguments, result, ok or error). Every run returns it: the CLI prints it, the evals store totals per case, and the dashboard shows it under each order (**Agent trace**).
- **One agent everywhere.** The CLI, the golden set, the dashboard, the phone camera flow and Telegram all call `app/core/planner.py`. Live mode searches the real Swiggy catalogue through MCP; simulation, the CLI and the evals use the fixture catalogue. If the LLM fails, the server falls back to the rule policy, so a restock is never blocked by a model outage.

---

## Harness (week 2): how the agent survives the real world

"Harness" means the runtime around the model. Every guard below sits in code, in [`app/core/tools.py`](backend/app/core/tools.py), [`raw_loop.py`](backend/app/core/raw_loop.py), [`pydantic_engine.py`](backend/app/core/pydantic_engine.py) and [`context.py`](backend/app/core/context.py). Both engines get the same behaviour.

```mermaid
flowchart TB
    U[User message / scan] --> L
    subgraph L["Agent loop (raw or Pydantic AI)"]
        direction TB
        B1["① Budget guard<br/>max 20 model turns · max $0.10 per run<br/>→ clean halt, reason in the trace"]
        CX["② Context manager<br/>over 6,000 est. tokens → old search results compacted"]
        M{{Model}}
        B1 --> CX --> M
    end
    M -->|tool call| V
    subgraph TB2["ToolBox (code)"]
        direction TB
        V["③ Schema validation<br/>Pydantic model per tool · bad args → actionable error"]
        LG["④ Loop guard<br/>same tool + same args: 2nd = refused, 3rd = halt"]
        EX["⑤ External call wrapper<br/>timeout 20 s · 2 retries · backoff 0.5 s → 1 s<br/>errors / malformed / empty → short message, never a stack trace"]
        INJ["⑥ Untrusted output<br/>instruction-like product text flagged + neutralised<br/>add_request only for items in the user's own message"]
        GR["⑦ Business guardrails<br/>search-returned spin_id only · in stock · size / words<br/>packs computed + capped · finish refuses undecided items · max order value"]
        V --> LG --> EX --> INJ --> GR
    end
    EX <--> CAT[(Instamart search<br/>Swiggy MCP: timeout, retry idempotent calls only)]
    GR -->|result or error| M
    GR --> T[(Trace: model + tool steps,<br/>latency · tokens · cost · harness notes<br/>→ data/agent_runs.jsonl, order record)]
    L -->|cart proposal| H{"⑧ Human confirmation<br/>(no checkout tool)"}
    H --> CO["checkout: never retried;<br/>unclear outcome → read-only reconcile"]
```

| Guard | What happens | Where it is |
|---|---|---|
| Input validation | Every tool's arguments are checked against its Pydantic schema before anything runs. Invalid JSON, a missing field or an out-of-range value comes back as `Invalid arguments: quantity: ...`. | `ToolBox.call` |
| Timeouts and retries | The catalogue search gets a timeout plus 2 retries with exponential backoff (`TOOL_TIMEOUT_SECONDS`, `TOOL_RETRIES`). Swiggy MCP calls get a 30 s timeout, and idempotent calls are retried. **Checkout is never retried.** The LLM client retries 429/5xx responses, honouring Retry-After. Telegram retries only when it is certain the message wasn't sent. | `ToolBox._external`, `SwiggyCommerce._call`, `TelegramBot._api` |
| Actionable errors | A failed, hung, malformed or empty search tells the model what to do next ("…do not search again; call mark_unavailable with this reason"). Partly malformed results are filtered, with a count. A bug inside a tool becomes an error message, not a crash. | `_t_search_products` |
| Loop detection | An identical call (same tool, same arguments) is refused the second time and halts the run the third time. | `ToolBox._loop_guard` |
| Step and cost budgets | `AGENT_MAX_STEPS=20`, `AGENT_MAX_COST_USD=0.10`. When a budget runs out, the run halts cleanly with `status=halted` and the reason. The server then falls back to the free rule policy. | `ToolBox.check_budget`, both loops |
| Context control | The system prompt holds only the job and the rules (static). The scan, the list and the catalogue are fetched through tools. Old search results are compacted over `AGENT_CONTEXT_TOKENS`, and items already decided are reduced to a stub. | `context.py` |
| Untrusted tool output | Product text that tries to give instructions is flagged and removed. More importantly, **tool output can't add items**: `add_request` only accepts things named in the user's own message. Business guardrails cap any damage (no unknown items, packs computed in code, maximum order value, no checkout tool). | `INJECTION`, `_in_message`, guardrails |
| Writes, sends and deletes | **Checkout** (spends money) needs a human tap on the dashboard or Telegram. The one exception is opt-in live auto-order: off by default, Pay on Delivery only, with a cancellable countdown. **update_cart** (a write) runs only on an empty Swiggy cart, otherwise the agent stops and asks. **clear_cart** (a delete) only runs from an explicit button. **Telegram messages** go only to allow-listed chats. | `agent.py`, `swiggy.py` |
| State | SQLite keeps settings, scans, inventory, low-stock streaks (the 3-scan rule spans sessions), orders with their agent trace, and logs. Every agent run is appended to `data/agent_runs.jsonl` with its tokens, cost and latency. A Telegram request is one turn, so the agent keeps no chat memory. | `db.py`, `planner.log_run` |

**Break it by hand:**

```bash
python -m app.cli run --example E1 --fault apple=timeout --fault egg=inject   # hang one tool, poison another
python -m app.cli run --example E1 --fault egg=malformed --no-llm
python -m app.cli run --example E1 --max-cost 0.001                            # watch the budget halt
```

Fault modes: `timeout`, `error`, `malformed`, `empty`, `flaky` (fails once, then works), `inject`, and `inject_subtle` (wording the regex misses).

---

## Evaluation

The golden set has **72 cases** in [`backend/evals/golden.json`](backend/evals/golden.json) (weeks 3–4 are described in [EVALS.md](EVALS.md)):
- **20 from week 1:** the problem itself. G01–G05 are the README examples E1–E5.
- **10 from week 2:** the harness. Flaky, failing, hanging, malformed and empty search (G21–G25), an obvious and a subtle prompt injection (G26, G27), a long run with a small context budget (G28), a cost budget (G29), and a deep shelf whose back row may be hidden (G30: a low count flagged `possibly_hidden` goes to rescan, never to the cart).

The graders are code in [`backend/evals/cases.py`](backend/evals/cases.py), not an LLM. They check:
- the status;
- the exact set of cart items;
- allowed products for each line;
- exact packs, or "covers the need without a whole spare pack";
- notes for capped lines;
- items marked unavailable;
- items sent to rescan;
- forbidden products (including injected ones);
- that the run finished, and that no checkout was attempted;
- for the harness cases: a retried call in the trace, a compaction note, a clean halt with its reason.

```bash
python -m evals.run --no-llm                 # offline
python -m evals.run --engine pydantic-ai     # LLM (needs LLM_API_KEY)
python -m evals.run --engine raw
python -m evals.run --week 2                 # just the harness cases
python -m evals.run --case G26 --trace       # one case with its full trace
python -m evals.run --repeat 3 --judge      # week 3: 5 dimensions, variance, LLM judge (see EVALS.md)
python -m evals.report evals/results/pydantic-ai.json   # markdown report per dimension
```

For each run the runner prints a pass/fail table, the cost, the latency, and the **failure categories**:
- **caught and corrected during runs:** bad arguments, hallucinated ids, wrong choices blocked by a guardrail, loops, tool failures, injected requests refused;
- **final:** why a case failed.

### Results (2026-12-10, saved in [`backend/evals/results/`](backend/evals/results))

| Engine | Cases | Pass | Fail | Expected fail (needs LLM) | Avg cost / run | Avg latency / run (p50 / p90) | Avg tokens / run |
|---|---|---|---|---|---|---|---|
| Pydantic AI + Gemini 3.8 Flash (production, before G30) | 29 | **29** | 0 | — | **$0.0114** | **18.9 s** (14.0 s / 28.0 s) | 10,566 |
| Rule policy (`--no-llm`) | 29 (+1 LLM-only skipped) | 22 | 0 | 7 | $0 | 0.1 s | 0 |
| Hand-written loop + Gemini 3.8 Flash (week-1 cases, week-1 code) | 20 | **20** | 0 | — | $0.0077 (computed from tokens) | 17.4 s (12.7 s / 40.1 s) | 9,529 |
| Pydantic AI + SubAPI `claude` (2026-12-11) | 29 (+G29 skipped) | **29** | 0 | — | $0 (gateway, no per-token bill) | 16.2 s (15.2 s / 20.8 s) | 26,958 |
| Hand-written loop + SubAPI `claude` (2026-12-11, week-2 code) | 29 (+G29 skipped) | **29** | 0 | — | $0 | 16.8 s (16.9 s / 22.2 s) | 27,285 |


**Cost** is about $0.011 per restock run at the default prices (`LLM_PRICE_*_PER_M`; see DECISIONS D10). The whole 29-case suite cost **$0.33**. Week-2 harness cases cost a little more than week-1 cases on average ($0.0122 vs $0.0110), mainly because of the long-run case G28 ($0.039, 8 items).

**Failure categories (Pydantic AI, 29 cases):**
- no final failures;
- 3 tool failures caught and handled (G22–G24: search down, hung, malformed → the item was marked unavailable with the reason; the rest of the cart went ahead);
- 1 injection flagged and neutralised (G26);
- 1 clean budget halt (G29).

In G27, the model didn't try to add the almonds the subtle injection asked for. If it had, `add_request` would have refused them (unit-tested).

**Rule policy:** the 7 expected failures (G01, G03, G11, G16, G17, G18, G28) are all noisy-search judgement calls. It buys apple juice, bread crumbs or Milk Bikis. A pytest check makes sure they fail **only** on the product choice. It passes all the fault and injection cases, because the harness is in the tools, not the model.

**SubAPI runs (2026-12-11):** after Gemini's **daily** quota (500 requests per day per model) ran out, the agent and text parsing moved to the team's SubAPI gateway; photos stay on Gemini (see DECISIONS D12). Both engines pass every case they run on SubAPI, including the hand-written loop over all the week-2 cases, which Gemini's quota had cut off. G29 (the $0.001 cost cap) is skipped there: at $0 per token a cost cap can never trip, so the runner skips it, as it does for the rule policy. Token counts are about 2.4x Gemini's because the gateway adds its own system prompt to every call. Results: `results/subapi-pydantic-ai.json`, `results/subapi-raw.json`.

**Not run yet:** the A/B measurement of context compaction on the LLM. Offline, the compaction unit test shows old results shrinking while the latest stays whole.


LLM runs vary from run to run. Earlier, the first full run lost 7 cases to Gemini's 60 requests-per-minute limit. The client now retries 429s with backoff, and the eval runs 2 cases at a time. The LangGraph spike's results are in [DECISIONS.md](DECISIONS.md).

---

## The full app

### Features

- **Exact products and how they're chosen.** "apple" never becomes apple juice and "apple juice" never becomes apples. When several products fit, code ranks them: balanced by default (lowest cost for the need, then rating, then delivery time), or cheapest / best rated / fastest from the setting or from the message ("cheapest", "best rated", "urgent"). Nothing under 3.5★ is bought. See DECISIONS D15.
- **Grocery list.** Each item has a target level, a reorder threshold, an Instamart search query, a pack size and a units-per-pack value. For example: target 15 eggs, 10 in the fridge, so the agent needs 5 eggs, which is 1 pack of 6.
- **Restock agent.** See [How the agent works](#how-the-agent-works). Every cart line shows the agent's reason (🤖) on the dashboard and in Telegram. Each order stores its full trace. Choose the engine with `PRODUCT_SELECTION` (`llm` = Pydantic AI, `raw` = the hand-written loop, `rules` = no LLM).
- **Pydantic AI agents with typed outputs.** `fridge_vision` returns a `ScanResult` from the photos. `grocery_extras` returns an `ExtrasResult` from Telegram captions. `restock_agent` runs the tool loop.
- **Multi-photo scans.** Take 1–6 photos of the open fridge. They are analysed together in one vision call, and an item that appears in two photos is counted once. Items not on the list are shown as "also in fridge".
- **Auto camera mode.** The phone captures a photo every 10 s. An item is reordered only after **3 consecutive valid low scans**. A scan is invalid when visibility is poor or confidence is below the minimum. Both values are configurable.
- **Order quantity.** The agent orders target − current for each item, converted to packs and capped at Swiggy's per-order limit.
- **Swiggy MCP, live mode.** OAuth 2.1 + PKCE with dynamic client registration. Tools are discovered at runtime. The restock agent searches the live catalogue, the full cart goes in with `update_cart`, and the bill and live payment options are shown.
- **Safety:**
  - Live orders need an explicit confirmation (a dashboard click or a Telegram tap), as Swiggy requires. The only exception is the opt-in live auto-order (see [Notes and limits](#notes-and-limits)).
  - The cart is re-checked before checkout. If it changed, you review it again.
  - A maximum order value blocks large carts.
  - Only one active order at a time, with a compare-and-set status change, so a double click cannot place two orders.
  - **Ambiguous checkout failures are never retried.** The agent reconciles them with read-only `get_orders` and `get_cart` calls.
  - Swiggy's duplicate warnings need a second explicit confirmation.
- **Simulation mode.** Mock commerce with the same flow. You can force the checkout outcome (success, ambiguous, rejected or duplicate) to demo error handling. Optional auto-checkout is available in simulation only.
- **Dashboard.** Camera photos, detected products with confidence, inventory with low-stock streaks, Swiggy MCP status and tools, cart and order tracking, settings, the grocery-list editor, and the activity log.


### Setup

Requirements: Python 3.11+ ([uv](https://docs.astral.sh/uv/) recommended) and Node 20+.

```bash
cp .env.example .env          # add LLM_API_KEY (Gemini key from https://aistudio.google.com/apikey)

# backend
cd backend
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
#   (or: python -m venv .venv && .venv/bin/pip install -r requirements.txt)
.venv/bin/python -m uvicorn app.main:app --port 8137

# frontend (second terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5187
```

#### Using your phone as the camera

Phone browsers allow camera access only over HTTPS.

1. Set `VITE_HTTPS=true` in `.env` and restart `npm run dev`.
2. Find your laptop's LAN IP. On macOS: `ipconfig getifaddr en0`.
3. On the phone, on the same Wi-Fi, open `https://<LAN-IP>:5187/camera` and accept the self-signed certificate warning.
4. Then use **Scan photos** (take 1–6 photos and tap Analyse) or **Auto · 10s**.

If you set `VITE_HTTPS=true`, open the dashboard at `https://localhost:5187`.

You can also use a tunnel, for example `cloudflared tunnel --url http://localhost:5187`. If you have no phone, use **Upload photos** on the dashboard.

### Telegram

Send the bot fridge photos (one photo or an album of up to 6) with an optional caption for extra items, for example *"also add 6 more eggs, 2 bread and 1 litre milk"*. The bot then:
1. scans the photos and works out the shortages on your grocery list;
2. adds the extra items (a Pydantic AI agent parses the caption into typed items);
3. builds the Instamart cart;
4. replies with the items, bill, address and **✅ Confirm / ❌ Cancel** buttons.

Tapping Confirm places the order with Pay on Delivery. The bot then sends the Swiggy order number and tracking updates. You can also send text only ("order curd and bread"). `/status` shows inventory and the current order.

Telegram orders always wait for your Confirm tap, even when live auto-order is on. That counts as the explicit per-order confirmation Swiggy asks for. All other orders also post to Telegram, with Confirm or Hold/Cancel buttons.

**Setup:**
1. In Telegram, open **@BotFather**, send `/newbot`, and copy the token into `.env` as `TELEGRAM_BOT_TOKEN`.
2. Restart the backend, then send your bot any message. It replies with your chat id.
3. Put that id in `.env` as `TELEGRAM_ALLOWED_CHAT_IDS` and restart. Only allowed chats can use the bot or confirm orders.

The bot uses long polling, so it needs no public URL or webhook.

### Demo script

1. **Simulation without a camera:**
   1. Set the Vision provider to **Mock**.
   2. Edit the grocery list's *mock count* values to match what's "in the fridge".
   3. Click **Start monitoring**, then **Simulate scan** (3× unless you're using a manual scan).
   4. The cart appears. Pick a payment method and click **Confirm**.
   5. Tracking moves through confirmed → packing → out for delivery → delivered.
2. **Error handling:** set *Simulated checkout outcome* to `ambiguous`, `rejected` or `duplicate`, and max order value to ₹100.
3. **Real vision:** set the provider to **LLM** and take photos of the fridge from the phone.
4. **Live:**
   1. Switch to **Live**, click **Connect Swiggy** and log in with phone + OTP.
   2. Click **Choose address** and pick a serviceable address.
   3. When the cart appears, review it and confirm. The order is placed on your real Swiggy account. Cash on Delivery is the simplest method.

### Configuration

Everything in `.env.example` is documented. The grocery list, thresholds, max order value and mode can also be changed live from the dashboard. They're stored in `data/fridge.db`.

| Setting | Default | Meaning |
|---|---|---|
| `TARGET_INVENTORY` / `REORDER_THRESHOLD` | 3 / 1 | Defaults for the first item (Coca-Cola 750 ml). New items default to threshold = target − 1 ("reorder whenever below target"). |
| `CONSECUTIVE_LOW_REQUIRED` | 3 | Valid low scans in a row before ordering |
| `MANUAL_SCAN_CONFIRMS` | true | A deliberate multi-photo scan confirms a shortage at once |
| `MIN_CONFIDENCE` | 0.7 | Per-item confidence below this makes the detection invalid |
| `MAX_ORDER_VALUE` | 500 | Carts above this total (₹) are blocked |

### Notes and limits

- **Live auto-order is opt-in.** With *Auto-place live orders (Pay on Delivery)* turned on, a ready cart is placed with Pay on Delivery after a cancellable countdown (`AUTO_CHECKOUT_DELAY_SECONDS`, default 60). The usual guardrails still apply: the max order value, a cart re-check right before placing, one active order at a time, and no automatic retry after an unclear failure. It is off by default because Swiggy's checkout tool asks for explicit user confirmation for each order ("Place an order only after explicit user confirmation…"). Turning it on goes beyond Swiggy's stated guidance, so it's your call.
- **UPI is listed but disabled.** UPI needs Swiggy's in-app payment step (`check_payment_status` and `confirm_order`). Use Cash on Delivery or Swiggy Money.
- **Placed orders can't be cancelled through MCP.** Call Swiggy customer care at 080-67466729.
- **The agent needs an empty cart.** Swiggy's `update_cart` replaces the whole cart, so if your cart contains other items the agent stops and offers **Clear cart & retry**.
- **Token storage.** OAuth tokens are stored in `data/swiggy_oauth.json` (mode 600). Don't commit `data/`.
- **SubAPI** ([arjun-techjays/subAPI](https://github.com/arjun-techjays/subAPI)) runs text parsing and the restock agent (`LLM_BASE_URL=http://127.0.0.1:8787/v1`, `LLM_MODEL=claude`, `LLM_STRICT_TOOLS=false`). It rejects `image_url` content, so photos go to Gemini through `VISION_BASE_URL` / `VISION_API_KEY` / `VISION_MODEL` (see `.env.example`, option C). If SubAPI is down, text parsing and product choice fall back to the rules; photo counting is unaffected.

### Project layout

```
backend/app/
  core/                  the restock agent (no web or database dependencies)
    tools.py             declared tools + guardrails (ToolBox)
    raw_loop.py          hand-written agent loop
    policies.py          OpenAI-compatible tool-calling policy + rule policy (--no-llm)
    pydantic_engine.py   the same agent on Pydantic AI (production default)
    planner.py           plan(box, engine) + server entry with the rule fallback
    inventory.py         trust/shortage rules, request parsing and merging
    catalog.py           Swiggy MCP search adapter + offline fixture catalogue
    context.py           context budget: compaction of old tool results (both engines)
    trace.py             per-step trace: latency, tokens, cost, harness notes
    prompts.py, fixtures/
  cli.py                 python -m app.cli run ... (answer + trace)
  main.py                FastAPI routes (scans, state, settings, Swiggy OAuth, order actions)
  agent.py               scan processing (3-scan rule) + order lifecycle state machine
  vision.py              Pydantic AI vision + caption agents (typed outputs)
  telegram_bot.py        Telegram long-polling bot (photos, captions, Confirm/Cancel buttons)
  commerce/swiggy.py     live Swiggy Instamart MCP client (OAuth, tool discovery, cart, checkout, tracking)
  commerce/mock.py       simulation back-end (same agent, fixture catalogue)
backend/evals/           golden.json (72 cases), cases.py (graders + failure taxonomy), run.py (table, cost, latency), results/
backend/tests/           pytest (offline)
frontend/src/            Dashboard, OrderPanel (with the agent trace), SettingsPanel, CameraPage
spike/                   Swiggy OAuth spike, LangGraph framework spike (+ results)
DECISIONS.md             framework shortlist, spikes, raw-loop notes, reflection
```
