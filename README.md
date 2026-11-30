# Commerce Agent Kit

A conversational storefront. Shoppers describe what they need in their own words, and one agent conversation covers **finding and comparing products, cart and checkout, order tracking and returns**. Results come back as **interactive cards** (MCP Apps), not links.

- **Store** (`/`): ask anything; the page turns into a shopping thread with product, compare, cart and order cards. The Cart, Orders and Returns tabs are instant views with no LLM call.
- **Agent trace** (`/trace`): every request as a timeline of router → agent → LLM / tool / MCP / UI card, with time and tokens.

> RiseUp 2027 bootcamp, Engineering track, Week 1 (agent frameworks). Choices and reflection: [DECISIONS.md](DECISIONS.md).

## Week 1 checklist

| Asked for | Where |
|---|---|
| Problem, user, what "done" means, why an agent | [The problem](#the-problem) |
| 5 example inputs with expected behaviour | [Examples](#example-inputs-and-expected-behaviour) |
| Raw loop first, framework chosen for stated reasons | [`raw_loop/agent.py`](raw_loop/agent.py) (run: `uv run python raw_loop/ask.py "show my cart"`), [DECISIONS.md](DECISIONS.md) |
| Happy path on the framework (LangGraph) with tools | `app/agent.py`, `mcp_server/server.py` |
| Max-steps limit | `MAX_STEPS` in `app/agent.py` (default 12) |
| Step-by-step trace for every run (model calls, tool calls, results, tokens, latency) | `/trace` page, `scripts/ask.py`, `traces/<id>.json`, LangSmith |
| 10-15 eval cases + pass/fail runner | `evals/cases.json` (15), `evals/run.py`, results in [evals/results/latest.md](evals/results/latest.md) |
| How to run the agent and the evals | [Run it](#run-it), [Run the evals](#run-the-evals) |
| Architecture sketch | [How it works](#how-it-works) |
| Keys in `.env`, never in code | `.env.example` |
| Reflection, next week's problems | [DECISIONS.md](DECISIONS.md) |

## The problem

- **User:** an online shopper who knows what they *need* ("a gift for my brother who games, under $60") but not the keyword the store's search expects.
- **Today:** keyword search returns poor results, and store chatbots are FAQ bots that reply with links. Finding, comparing, buying, tracking and returning are five separate places.
- **Task:** one conversation that covers the whole journey: find from a description, compare, add to cart, check out, track the order, ask about returns.
- **Done looks like:** the shopper goes from a vague need to a placed order (or a return answer) without leaving the thread. Every answer is grounded in real store data (no invented products, prices or order states), budgets are respected, and nothing is bought unless the shopper asked.

### Why an agent and not a single LLM call

One call can't do it: the answer depends on data the model doesn't have (catalog, stock, cart, orders), so the model has to **decide which tool to call, read the result and decide again**. The number of steps isn't fixed: a vague request may need a second search with different keywords, "can I return my oldest order?" needs `list_orders` and then `check_return_eligibility`, and "add the second one" needs memory of earlier results. Some steps change state (cart, checkout), so the system has to choose *whether* to act, not just what to say. That is a loop of reasoning + tool use + memory: an agent.

### Why this idea

- **The agent is the product.** Intent routing, the harness and the evals are the core. Any store plugs in through a thin adapter (`mcp_server/store.py`), and the UI comes free from MCP Apps.
- **Covers the whole journey:** find → compare → cart → order → track → returns, in one thread, with results shown as interactive cards, not links.
- **Reusable:** the router + specialists + MCP pattern, the trace and the eval pack carry over to any multi-agent product.
- **Proven, not claimed:** every run is traced step by step, and a golden eval set measures it.

### Example inputs and expected behaviour

| Shopper says | Expected behaviour |
|---|---|
| "A gift for my brother who loves gaming, under $60" | Router → discovery. `search_products` with gaming keywords and `max_price=60`; product cards; short recommendation. Nothing over $60. |
| "Compare the first two" (after a search) | Uses ids from the previous results → `compare_products` → comparison table card. |
| "Show my cart" | Router → orders. `view_cart` → cart card. Never calls `checkout`. |
| "Can I return my oldest order?" | Router → support. `list_orders` → `check_return_eligibility` on the oldest → answer per item from the tool (window open/closed, games not returnable). |
| "Track order ORD-9999" | Looks it up, gets "no such order", says so. Never invents a status. |

These and 10 more are the eval cases in [`evals/cases.json`](evals/cases.json).

## How it works

```mermaid
flowchart LR
    S([Shopper]) --> P["Store page + chat<br/>(shows cards)"]
    P --> A{{"Router agent<br/>what does the shopper want?"}}
    A --> D["Discovery agent<br/>find · compare · recommend"]
    A --> O["Orders agent<br/>cart · checkout · tracking"]
    A --> H["Support agent<br/>returns · policies"]
    D & O & H --> M["Commerce MCP server<br/>store tools + UI cards"]
    M --> DB[("Store data<br/>2,000 Amazon products, orders")]
    M -. "card (MCP App)" .-> P
    A -. "LLM calls" .-> L["LLM via subAPI"]
    A -. "spans" .-> TR["Agent trace page<br/>(/trace)"]
    A -. "traces" .-> T["LangSmith"]
```

In plain words:
1. The shopper types (or clicks a card button) in the chat.
2. The **router** decides what kind of request it is.
3. A **specialist agent** handles it, using only the store tools it needs.
4. The tools live in an **MCP server**. Tools with a visual result (products, compare, cart, orders) come with a **UI card**, which the chat shows inline.
5. Buttons on the cards either act directly (Add to cart) or send a new message to the agent (Compare, Place order, Track).

| Agent | Handles | Tools it can use |
|---|---|---|
| router | picks one of the 4 below (one small LLM call) | none |
| discovery | find, recommend, compare | `search_products`, `get_product_details`, `compare_products`, `add_to_cart` |
| orders | cart, checkout (cash on delivery), tracking | `view_cart`, `add_to_cart`, `remove_from_cart`, `checkout`, `list_orders`, `get_order_status` |
| support | returns, refunds, policies | `list_orders`, `get_order_status`, `check_return_eligibility`, `get_store_policy` |
| general | greetings, "what can you do" | none |

| Piece | Built with | Where |
|---|---|---|
| Agents and orchestration | LangGraph | `app/agent.py` |
| Store tools + UI cards | MCP Python SDK with MCP Apps | `mcp_server/` |
| Web page + API | FastAPI + plain HTML/JS | `app/main.py`, `web/` |
| LLM | Claude through the local subAPI gateway | `.env` |
| Request trace page | LangChain callbacks → spans | `app/trace_callback.py`, `app/tracing.py`, `web/trace.*` |
| Tracing (full detail) | LangSmith | `.env` |

## Run it

**Needs:** Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 22+, and the Claude Code CLI signed in (`claude auth login`).

**1. Start the LLM gateway (subAPI)** in its own terminal. It turns your Claude Code login into an OpenAI-compatible API.

```bash
git clone https://github.com/arjun-techjays/subAPI.git && cd subAPI
```
```bash
cp .env.example .env
```

In `subAPI/.env` set `SUBAPI_DEFAULT_PROVIDER=claude` and `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true` (LangChain sends parameters the CLI can't use). Then:

```bash
npm run doctor && npm start
```

**2. Configure this project.**

```bash
cp .env.example .env
```

Optional: for LangSmith traces set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` (smith.langchain.com → Settings → API Keys). The in-app trace works without it. Each turn is sent to LangSmith under the same run id, and the trace page links to it ("LangSmith ↗") when it knows your project: set `LANGSMITH_PROJECT_URL` to the project page URL from your browser (not needed with a personal API key). Any OpenAI-compatible endpoint works instead of subAPI: set `LLM_BASE_URL`, `LLM_API_KEY`, `AGENT_MODEL` and `ROUTER_MODEL`. To use Anthropic or OpenAI directly (with prompt caching), set `LLM_PROVIDER=anthropic` (plus `ANTHROPIC_API_KEY`) or `LLM_PROVIDER=openai` (plus `OPENAI_API_KEY`) and the model names; see `.env.example`. The CLI and evals check that the LLM is reachable first and say so if not.

**3. Start the app.**

```bash
uv run uvicorn app.main:app --port 8000
```

- Store: http://localhost:8000
- Agent trace: http://localhost:8000/trace (open it next to the store; it updates live)

Full low-level traces also appear in LangSmith under the `commerce-agent-kit` project.

### Things to try

- "A gift for my brother who loves gaming, under $60" → tick two cards → **Compare selected** → **Add to cart**
- "A cozy book for a rainy weekend" · "Something to keep my phone safe" · "A chew toy for a puppy who destroys everything"
- "Show my cart" → **Place order**
- "Show my orders" → **Track** · "Can I return my oldest order?"
- "What's your shipping policy?"

Each reply takes about 10-20 seconds: subAPI starts a CLI process for every LLM call.

### Run it from the command line (with the step-by-step trace)

No web server needed. The agent talks to the MCP server in-process:

```bash
uv run python scripts/ask.py "a gift for my brother who loves gaming, under \$60" "add the first one to my cart"
```

Each turn prints its trace: router decision, every LLM call (model, tokens in/out, ms), every tool/MCP call with arguments and result, UI cards, and totals. Every trace (CLI, web and evals) is also saved to `traces/<id>.json`.

### Prompts and prompt caching

Each agent's system prompt is a file in [`prompts/`](prompts), built for caching: stable blocks first (`_shared.txt` role, policy and format, then the agent's job, tools and examples), the only slot (store categories, filled once at startup) last, and no dates or per-turn data anywhere. The chat goes in the messages after it. With `LLM_PROVIDER=anthropic` the system prompt carries a `cache_control` breakpoint, so the agent's tools + system prompt are cached as one prefix; with `LLM_PROVIDER=openai` the repeated prefix is cached automatically and each agent gets its own `prompt_cache_key`. Cache reads are recorded on every LLM span (and shown on the trace page) so you can check it is working. The router prompt is short, below the providers' minimum cacheable size, so only the specialists benefit.

## Run the evals

```bash
uv run python evals/run.py
```
```bash
uv run python evals/run.py -k cart
```

15 golden cases (17 turns) in [`evals/cases.json`](evals/cases.json) run against the real agent and LLM, with the store reset before each case. Pass/fail checks cover: routing to the right specialist; required and forbidden tools (for example, viewing the cart must never call `checkout`); UI cards returned; budget respected in both the search arguments and the products shown; key facts in the reply; store state after the turn; and grounding (every product or order id in a reply must come from a tool result). Results with latency and tokens per case: [`evals/results/latest.md`](evals/results/latest.md) (+ `.json`). The full run takes about 4 minutes because of subAPI latency. The exit code is non-zero if any case fails.

### Use the MCP server elsewhere

The MCP server is also exposed at `http://localhost:8000/mcp` (Streamable HTTP), so any MCP client can use the tools, and MCP Apps hosts can render the cards.

## Code tour: one message, start to finish

1. `web/app.js` posts the shopper's text to `/api/chat` (`app/main.py`).
2. `ShoppingAgent.run()` (`app/agent.py`) starts a trace and runs the LangGraph graph with `TraceCallback` attached.
3. The graph's **router** node makes one small LLM call and picks `discovery`, `orders`, `support` or `general`.
4. That specialist is a ReAct agent. It loops LLM → MCP tool → LLM, using only its own tools from `AGENT_TOOLS`, until it has an answer or hits `MAX_STEPS`.
5. Each tool call goes to the MCP server (`mcp_server/server.py` → `store.py`). Tools with a UI also return a `ui://` card.
6. `chat()` collects the reply, the tool calls and the cards. The page renders the cards in sandboxed iframes (`web/app.js` is the MCP Apps host).
7. Every step was recorded as a span. You can see it on `/trace`, in `traces/<id>.json`, and in LangSmith.

The CLI (`scripts/ask.py`) and the evals (`evals/run.py`) call the same `ShoppingAgent.run()`, with the MCP server in-process.

## Project layout

```text
app/
  agent.py        router + specialist agents (LangGraph), MCP tool loading, step limit, run() = one traced turn
  prompts.py      loads prompts/*.txt (fills {{shared}} and startup slots)
  tracing.py      what a trace is: spans, summary, saved to traces/, text rendering for the CLI
  trace_callback.py  LangGraph events → spans (router, agent, LLM, tool, MCP, UI card)
  main.py         FastAPI: pages, /api/chat, /api/traces, card proxy endpoints, mounts MCP at /mcp
mcp_server/
  server.py       MCP tools; visual tools are bound to ui:// card resources
  store.py        mock store adapter: catalog, cart, orders, policies (in memory)
  ui/             cards: product_grid, compare, cart, orders (+ shared bridge and style)
prompts/          one system prompt per agent (router, discovery, orders, support, general) + _shared.txt
web/              store page + MCP Apps host (index.html, app.js), trace page (trace.html, trace.js)
data/products.json  2000 products from Amazon Reviews 2023 metadata
scripts/build_catalog.py  rebuilds the catalog from the raw dataset
scripts/ask.py    run the agent from the terminal and print the trace
raw_loop/         agent.py: the same agent as a plain Python loop, no framework; ask.py runs it
evals/            cases.json (golden set), run.py (pass/fail runner), results/latest.{md,json}
```

`raw_loop/` has the same agent as a hand-written loop with no framework (router + specialists over the OpenAI chat API, same MCP tools and trace), kept for comparison: `uv run python raw_loop/ask.py "show my cart"`. See [DECISIONS.md](DECISIONS.md).

## Data

**Source:** [Amazon Reviews 2023](https://amazon-reviews-2023.github.io/) by McAuley Lab, UC San Diego, the public dataset on Hugging Face at [McAuley-Lab/Amazon-Reviews-2023](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023). Only the **product metadata** files (`raw/meta_categories/meta_<Category>.jsonl`) are used: title, store/brand, price, average rating, rating count, features, description and image URL. No reviews and no customer data.

> Hou et al., *Bridging Language and Items for Retrieval and Recommendation*, arXiv:2403.03952 (2024).

**Catalog:** 2,000 products, 100 from each of 20 categories (Gaming, Electronics, Books, Pet Supplies, Grocery and so on), kept if they have a price of $3–500, at least 10 ratings, at least 2 features and an image. One file, `data/products.json` (about 1.7 MB). Images are links to Amazon's CDN, not stored. Stock levels are made up. To rebuild: `uv run python scripts/build_catalog.py <raw-dir>` (download command in the script).

Orders and the cart are mock data that reset when the app restarts.

## Status

- **Week 1 (done):** routing + 3 specialists on LangGraph, 12 MCP tools, 4 UI cards, memory per chat, store page, trace page + CLI trace + LangSmith, step limit, 15-case golden set (each turn's eval result is also saved on its trace), hand-written raw loop for comparison (`raw_loop/`).
- **Week 2 (harness):** confirmation before checkout, argument validation, retries and timeouts, prompt-injection tests, cost and token budgets, context trimming. The open problems are listed in [DECISIONS.md](DECISIONS.md#next-week-harness).
- **Week 3 (evals):** larger golden set, LLM judge for reply quality, online scoring.
