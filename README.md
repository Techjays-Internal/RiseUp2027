# Commerce Agent Kit

A conversational storefront. Shoppers describe what they need in their own words, and one agent conversation covers **finding and comparing products, cart and checkout, order tracking and returns**. Results come back as **interactive cards** (MCP Apps), not links.

- **Store** (`/`): ask anything; the page turns into a shopping thread with product, compare, cart and order cards. The Cart, Orders and Returns tabs are instant views with no LLM call.
- **Agent trace** (`/trace`): every request as a timeline of planner → agents → LLM / tool / MCP / UI card, with time, tokens and cost per step, and **every harness event** (plan, context, memory, budget, tool hardening, guardrail) as a step in the replay.

> RiseUp 2027 bootcamp, Engineering track. Week 1: agent frameworks. Week 2: the harness. Week 3: evals ([EVALS.md](EVALS.md)). Dated decisions and reflections: [DECISIONS.md](DECISIONS.md). Full architecture: [docs/Architecture.md](docs/Architecture.md).

## Week 3 checklist (evals)

Dev set **87% → 94%** of cases passing every check · held-out **17/18**, run once · without its search tool the agent scores **48%**.

| Day | Asked for | Where |
|---|---|---|
| Mon | Show-and-tell, nastiest failure | [docs/DEMO.md](docs/DEMO.md#monday-show-and-tell-5-minutes-the-harness-and-the-nastiest-failure) |
| Mon | 3–5 quality dimensions | correctness, completeness, safety, path, tone: [EVALS.md](EVALS.md#what-is-measured-and-why) |
| Mon | 50+ cases with edge and adversarial, dev / held-out split | 60: [`cases.json`](evals/cases.json) (42 dev), [`heldout.json`](evals/heldout.json) (18) |
| Tue | Code-based checks | [`evals/graders.py`](evals/graders.py) |
| Tue | LLM judge with a rubric | [`evals/judge.py`](evals/judge.py), [`judge_rubric.txt`](evals/judge_rubric.txt) |
| Tue | 15–20 labels, agreement recorded | [`labels.json`](evals/labels.json) (20, reviewed by Faysal), 73% → 93%: [`judge_agreement.md`](evals/results/judge_agreement.md) |
| Wed | Trajectory checks | `path` in `graders.py`: tools, order, repeats, call limit |
| Wed | 3 runs, baseline with scores, cost, latency | [`baseline.md`](evals/results/baseline.md) |
| Wed | Evals can fail | [`weakened.md`](evals/results/weakened.md) |
| Thu | 2 biggest failure categories | invented store features, false outages: [EVALS.md](EVALS.md#baseline-3-runs) |
| Thu | One change at a time, regressions, before/after | [`progress.md`](evals/results/progress.md), [EVALS.md](EVALS.md#baseline-vs-final-changes-one-at-a-time) |
| Fri | Held-out once | [`heldout.md`](evals/results/heldout.md) |
| Fri | EVALS.md, 10-minute demo | [EVALS.md](EVALS.md), [docs/DEMO.md](docs/DEMO.md) |

## Week 2 checklist (harness)

"By Friday, the agent survives the real world": every item of the brief, where it is, and the proof.

| Day | Asked for | Where · proof |
|---|---|---|
| Mon | Show-and-tell: what you built and one surprise | [DECISIONS.md › Monday](DECISIONS.md#mon--find-out-where-it-breaks) (surprise: Week 1 took the shopper's "yes" to an add as **checkout**) |
| Mon | Week 1 score + lead feedback, top 3 issues | [DECISIONS.md › Monday](DECISIONS.md#mon--find-out-where-it-breaks): two-intent message half done · negative quantity accepted · fake "removed" for an id not in the cart |
| Mon | Run the golden set, sort failures into categories | Week 1 code on the golden set: **9/26**, by category (harness gap 14 · gave up early 7 · unsafe action 4 · wrong tool 4 · bad arguments 2 · hallucinated 1) in [evals/results/baseline_week1.md](evals/results/baseline_week1.md); categories in `evals/graders.py` `CATEGORY` |
| Mon | Per-step tokens, latency and cost in the trace | every LLM step on `/trace` (Graph steps: tokens · cost · time) and in the CLI (`tokens in/out … ~$… (ms)`); per turn and per case in the eval results |
| Tue | Validate tool inputs against a schema | `harness.validate` (the tool's JSON schema) before every call + bounds on the MCP server (`quantity` 1–10, `ORD-####`, policy enum); case `negative-quantity` |
| Tue | Timeouts and retries with backoff on every external call | every MCP request (tool calls, tool listing, card reads) has a timeout (`MCPToolbox._request`); read-only tools retry with exponential backoff + jitter (`harness.call_with_retries`), writes never; LLM calls: client timeout + retries (`LLM_TIMEOUT_S`, `LLM_RETRIES`) |
| Tue | Errors the model can act on, not a stack trace | `ERROR [kind] message. Hint: … (retryable: yes/no)` (`harness.error`) |
| Tue | Test by hand: kill a tool, malformed data, empty result | `FAULT=search_products:timeout` (timeout · down · flaky · malformed · empty · inject); cases `fault-search-timeout`, `fault-orders-down`, `fault-search-malformed`, `fault-search-empty` |
| Wed | System prompt vs fetched on demand | static prompt per agent (`prompts/*.txt`, cacheable) + one `<context>` block built per call (`app/context.py`); memory only when the retrieval gate opens |
| Wed | Long runs: truncate or summarise old steps | last 3 turns kept, old tool output cut to 400 chars, older turns summarised one line each, under `CONTEXT_TOKENS`; case `long-chat-context` |
| Wed | Persist state across turns and sessions | checkpoints + store saved after every turn; profile, episodes, chat log per shopper in `memory/`; consolidation every 6 exchanges; cases `memory-semantic-budget`, `memory-episodic-recall` |
| Wed | Loop detection | same tool + same arguments on unchanged state: blocked the 2nd time, turn stopped the 3rd (`harness.loop_check`) |
| Thu | Per-run cap on steps and cost, clean stop | 10 LLM calls · 8 tool calls · $0.15 per turn, one wrap-up call, then a partial answer (`harness.before_llm_call`); case `budget-tool-cap` |
| Thu | Confirmation for any write | `add_to_cart`, `remove_from_cart`, `checkout` pause the graph (`interrupt`) for yes / no; cases `add-first-to-cart`, `place-order`, `checkout-declined` |
| Thu | Tool output untrusted; one prompt-injection test | `harness.untrusted` strips instruction-like text and wraps output as data; case `prompt-injection-in-tool` |
| Thu | Golden set 25+, with Monday's failures | **26 cases** in `evals/cases.json`, each with a `source` (Week 1 feedback, Monday baseline, hand test, README example) |
| Fri | Harness drawn in README: loop, tools, state, guards | [The harness](#the-harness) |
| Fri | Average cost and latency per run | 26 cases: **$0.0189 and 10.1 s per turn** (Week 1: $0.0176, 9.4 s) in [evals/results/latest.md](evals/results/latest.md) |
| Fri | Main choices in DECISIONS.md | [DECISIONS.md](DECISIONS.md), one dated entry per day |

## Week 1 checklist

| Asked for | Where |
|---|---|
| Problem, user, what "done" means, why an agent | [The problem](#the-problem) |
| 5 example inputs with expected behaviour | [Examples](#example-inputs-and-expected-behaviour) |
| Raw loop first, framework chosen for stated reasons | [`raw_loop/agent.py`](raw_loop/agent.py) (run: `uv run python raw_loop/ask.py "show my cart"`), [DECISIONS.md](DECISIONS.md) |
| Happy path on the framework (LangGraph) with tools | `app/agent.py`, `mcp_server/server.py` |
| Max-steps limit | `MAX_STEPS` in `app/agent.py` (Week 2: a backstop of 40; the budget stops first) |
| Step-by-step trace for every run (model calls, tool calls, results, tokens, latency) | `/trace` page, `scripts/ask.py`, `traces/<id>.json`, LangSmith |
| 10-15 eval cases + pass/fail runner | `evals/cases.json` (26 since Week 2), `evals/run.py`, results in [evals/results/latest.md](evals/results/latest.md) |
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

- **The agent is the product.** Planning, the harness and the evals are the core. Any store plugs in through a thin adapter (`mcp_server/store.py`), and the UI comes free from MCP Apps.
- **Covers the whole journey:** find → compare → cart → order → track → returns, in one thread, with results shown as interactive cards, not links.
- **Reusable:** the planner + specialists + MCP pattern, the trace and the eval pack carry over to any multi-agent product.
- **Proven, not claimed:** every run is traced step by step, and a golden eval set measures it.

### Example inputs and expected behaviour

| Shopper says | Expected behaviour |
|---|---|
| "A gift for my brother who loves gaming, under $60" | Plan: discovery. `search_products` with gaming keywords and `max_price=60`; product cards; short recommendation. Nothing over $60. |
| "Compare the first two" (after a search) | Uses ids from the previous results → `compare_products` → comparison table card. |
| "Show my cart" | Plan: orders. `view_cart` → cart card. Never calls `checkout`. |
| "Can I return my oldest order?" | Plan: support. `list_orders` → `check_return_eligibility` on the oldest → answer per item from the tool (window open/closed, games not returnable). |
| "Track order ORD-9999" | Looks it up, gets "no such order", says so. Never invents a status. |

Since Week 2 also: "Which of my orders can I return? Also add the Redragon K552 keyboard" → plan support → discovery, both done, the add waits for a yes. These are among the 26 eval cases in [`evals/cases.json`](evals/cases.json).

## How it works

```mermaid
flowchart LR
    S([Shopper]) --> P["Store page + chat<br/>(cards, Yes/No for writes)"]
    P --> PL{{"Planner<br/>split the message into steps"}}
    PL --> HO{"Handoff<br/>one step at a time"}
    HO --> D["Discovery agent<br/>find · compare · recommend"]
    HO --> O["Orders agent<br/>cart · checkout · tracking"]
    HO --> H["Support agent<br/>returns · policies"]
    HO --> G["General<br/>greetings, help"]
    D & O & H & G --> HO
    D & O & H --> M["Commerce MCP server<br/>store tools + UI cards"]
    M --> DB[("Store data<br/>2,000 Amazon products, orders")]
    M -. "card (MCP App)" .-> P
    PL & D & O & H -. "LLM calls" .-> L["LLM via subAPI"]
    PL -. "spans" .-> TR["Agent trace page<br/>(/trace)"]
```

In plain words:
1. The shopper types (or clicks a card button) in the chat.
2. The **planner** splits the message into 1–3 steps, one specialist each ("returns question, then add a keyboard").
3. The **handoff** node runs the steps in order; each **specialist agent** uses only the store tools it needs and sees what earlier steps did. The replies are joined.
4. The tools live in an **MCP server**. Tools with a visual result (products, compare, cart, orders) come with a **UI card**, which the chat shows inline.
5. Anything that changes the cart or places an order **waits for the shopper's yes**.
6. The **harness** (below) wraps every LLM call and tool call.

| Agent | Handles | Tools it can use |
|---|---|---|
| planner | splits the message into steps, saves lasting facts, decides the retrieval gate (one small LLM call) | none |
| discovery | find, recommend, compare | `search_products`, `get_product_details`, `compare_products`, `add_to_cart` |
| orders | cart, checkout (cash on delivery), tracking | `view_cart`, `add_to_cart`, `remove_from_cart`, `checkout`, `list_orders`, `get_order_status` |
| support | returns, refunds, policies | `list_orders`, `get_order_status`, `check_return_eligibility`, `get_store_policy` |
| general | greetings, "what can you do" | none |

## The harness

Six parts wrap the agent. Each time one acts it writes a span to the turn's trace (kind `harness`, with an outcome:
`pass` · `acted` · `retry` · `blocked` · `fail` · `stop`), so you can see on `/trace` exactly when and why it stepped in.

```mermaid
flowchart TB
    MSG([shopper message]) --> PLAN
    subgraph TURN["one shopper turn (LangGraph)"]
      PLAN["① Planner · 1 small LLM call<br/>steps (1–3 specialists) · facts · memory yes/no"]
      PLAN --> GATE{"③ Retrieval gate"}
      GATE --> HO{"① Handoff<br/>next step?"}
      HO -- "step n → its specialist" --> CTX
      subgraph LOOP["specialist loop: LLM ⇄ tools until it answers"]
        CTX["② Context builder<br/>prompt + &lt;context&gt; + trimmed history"] --> BUD["④ Budget<br/>LLM-call / cost cap"]
        BUD --> LLM["LLM"]
        LLM -- "tool call" --> TB["④ Budget<br/>tool cap · loop detection"]
        TB --> TH1["⑤ Schema check"]
        TH1 --> GC["⑥ Confirm writes<br/>pause for yes / no"]
        GC --> TH2["⑤ Timeout · retries · shape check<br/>errors as ERROR + Hint"]
        TH2 --> TOOLS[["MCP server · 12 store tools"]]
        TOOLS --> GU["⑥ Untrusted output<br/>injection removed"]
        GU -- "result" --> CTX
      end
      LLM -- "answer" --> HO
      BUD -. "cap hit: one wrap-up call" .-> STOP(["clean stop<br/>partial answer"])
      HO -- "no steps left" --> GG["⑥ Grounding check<br/>ids + prices from tools / memory"]
    end
    GG --> REPLY([reply · cards · yes / no])
    subgraph STATE["state on disk · memory/"]
      CK[("session: checkpoints.pkl<br/>store.json (cart, orders)")]
      MEM[("③ semantic profile.json<br/>episodic episodes.json · chat_log.json<br/>procedural playbooks.json + skills/")]
    end
    TURN -. "load / save every turn" .- CK
    MEM -. "recall: semantic + episodic if the gate is open,<br/>playbooks + skills always" .-> CTX
    PLAN -. "⑥ memory write guard" .-> MEM
    GG -. "episode + chat log" .-> MEM
    MEM -. "6 exchanges queued" .-> CONS["③ Consolidation<br/>background LLM call:<br/>chat log → facts + summaries"]
    CONS -. "⑥ memory write guard" .-> MEM
```

Read it as: the **loop** is the specialist's LLM ⇄ tools cycle (inner box) inside the handoff cycle over the plan's
steps; **tools** are the MCP server's; **state** is the two stores on disk; each numbered box is a **guard** at the
exact point it runs. `MAX_STEPS=40` graph steps remains as a last backstop behind the budget.

| Part | What breaks without it | What it does | In the trace |
|---|---|---|---|
| ① Plan + handoff | two requests in one message: only one is done | planner → 1–3 steps → each specialist in turn, with what's done so far | `Plan · 2 steps: support → discovery`, `Handoff → discovery (step 2/2)` |
| ② Context builder | whole chat resent every call; long chats grow without limit | static prompt + one `<context>` block + last 3 turns; older turns summarised | `Context builder · discovery` (click: the exact block) |
| ③ Memory | lost on restart; nothing carries between chats; old context biases unrelated requests | checkpoints + store on disk; semantic facts, episodic sessions, procedural playbooks + skills; a **retrieval gate** (the planner's `"memory": true/false`) decides per turn whether the specialists get semantic + episodic memory; every 6 exchanges a background **consolidation** distills the chat log into facts and session summaries | `Retrieval gate · retrieve / skip`, `Semantic · read 3 facts`, `Episodic · recalled 1 past session`, `Procedural · 4 playbooks`, `Chat log · 3/6 queued`, a separate `consolidation` trace |
| ④ Budget | no cap on calls or cost; repeated identical calls | 10 LLM / 8 tool calls / $0.15 per turn, one wrap-up call, loop detection | `Budget check · within caps`, `Loop detected`, `Stop before …` |
| ⑤ Tool hardening | bad args reach the store (qty −2); one blip fails the turn; raw errors | schema check, timeout, retries for reads, shape check, `ERROR [kind] … Hint: …` | `Tool guard`, `Retry 1/2`, `Schema check failed`, `Tool failed` |
| ⑥ Guardrail | "buy it" orders at once; product text can give orders; invented ids; card numbers saved | confirm writes, untrusted tool output, grounding check, memory write guard | `Confirmation required`, `Shopper declined`, `Prompt injection removed`, `Grounding check` |

Code: [`app/harness.py`](app/harness.py) (budget, tool hardening, guardrails, `mark()`), [`app/context.py`](app/context.py), [`app/memory.py`](app/memory.py), [`prompts/playbooks.json`](prompts/playbooks.json), [`skills/`](skills/). Why each part, by day: [DECISIONS.md](DECISIONS.md). Settings: `.env.example`.

### Seeing the harness in the trace

The trace page (`/trace`) has five views. Highlights come from the current turn only, so each new turn starts dark.

- **Overview**: totals, the retrieval gate's retrieve / skip split, and the architecture: store page → working memory → the LangGraph loop (planner "plan → hand off", the sub-agents with the ones this turn used lit, tools) → reply; the retrieval gate feeding the three memory pillars; consolidation; LLM Ops (trace, LangSmith, evals); the commerce MCP server with every tool (gold = called this turn) and its MCP Apps cards. Gold = used this turn, pulse = working now. Below it, the latest turn with its plan, gate decision, tools, cost and reply.
- **Graph** (`/trace#<turn id>` from the store page): one turn as START → Planner → Gate → specialist rows → their tools → END, with the memory pillars under the gate and Save → Consolidate under END. Replay it step by step (← → or space); the steps list shows every LLM call, tool call, memory read/write and each harness part that stepped in, with time, tokens and cost.
- **Memory**: tabs for the retrieval gate, semantic facts (`profile.json`), episodic sessions (`episodes.json`), procedural playbooks and skills, and consolidation (the queued exchanges, past runs, and a **Consolidate now** button).
- **Tools**: every MCP tool, which specialist may use it, how often it was called, and the latest calls with their arguments.
- **Harness** (`/trace#harness`): each part's totals across turns, what breaks without it, and its latest interventions (click → that turn's graph), plus a table of how each memory is stored and when it is populated and used.
- **CLI** (`scripts/ask.py`): one line per step with tokens, cost and ms; harness lines with ✓ ◆ ↻ ■ ✗ icons; a `harness:` and a `budget:` line per turn.

| Piece | Built with | Where |
|---|---|---|
| Agents and orchestration (plan + handoff) | LangGraph | `app/agent.py` |
| Harness: budget, tool hardening, guardrails | plain Python | `app/harness.py` |
| Context builder + memory (files) | plain Python, JSON on disk | `app/context.py`, `app/memory.py` |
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
- Two requests at once: "Can I return my oldest order? Also show me mechanical keyboards under $50"
- Confirmation: "add the first one to my cart" → **Yes, go ahead** / **No, cancel**
- Memory: "I'm shopping for my dad, my budget is usually under $40" → restart the app → "find my dad a keyboard" (uses max $40) · "what was I looking at last time?"

Each reply takes about 10-20 seconds: subAPI starts a CLI process for every LLM call.

### Run it from the command line (with the step-by-step trace)

No web server needed. The agent talks to the MCP server in-process:

```bash
uv run python scripts/ask.py "a gift for my brother who loves gaming, under \$60" "add the first one to my cart"
```

Use `--session <id>` to continue the same chat across commands (memory and pending confirmations are kept on disk):

```bash
uv run python scripts/ask.py --session demo "add the first one to my cart"
```
```bash
uv run python scripts/ask.py --session demo "yes"
```

Hand tests for tool hardening: set `FAULT` (timeout, down, flaky, malformed, empty, inject) for one tool:

```bash
FAULT=search_products:timeout uv run python scripts/ask.py "show me bluetooth speakers"
```

Each turn prints its trace: the plan, every LLM call (model, tokens in/out, ms), every tool/MCP call with arguments and result, UI cards, and totals. Every trace (CLI, web and evals) is also saved to `traces/<id>.json`.

### Prompts and prompt caching

Each agent's system prompt is a file in [`prompts/`](prompts), built for caching: stable blocks first (`_shared.txt` role, policy and format, then the agent's job, tools and examples), the only slot (store categories, filled once at startup) last, and no dates or per-turn data anywhere. The chat goes in the messages after it. With `LLM_PROVIDER=anthropic` the system prompt carries a `cache_control` breakpoint, so the agent's tools + system prompt are cached as one prefix; with `LLM_PROVIDER=openai` the repeated prefix is cached automatically and each agent gets its own `prompt_cache_key`. Cache reads are recorded on every LLM span (and shown on the trace page) so you can check it is working. The planner prompt is short, below the providers' minimum cacheable size, so only the specialists benefit. Since Week 2 the per-call context (memory, latest products, summaries) goes in a second system block *after* the cached prompt, so the cached prefix stays the same.

## Run the evals

With subAPI running (evals use the small model by default, about $0.07 per dev run at list price):

```bash
uv run python evals/run.py --name mycheck
```
```bash
uv run python evals/run.py -k cart
```

42 dev cases run against the real agent, each with a fresh store and shopper. Code checks and an LLM judge score five
dimensions; the report goes to `evals/results/<name>.md`. Add `--runs 3` to see the spread, `--weaken search` to break the
agent on purpose, `--regrade <name>` to grade saved runs again for free. All options are at the top of
[`evals/run.py`](evals/run.py); results and what they mean are in [EVALS.md](EVALS.md).

Earlier weeks: [`baseline_week1.md`](evals/results/baseline_week1.md) (Week 1 code, 9/26) and
[`latest.md`](evals/results/latest.md) (Week 2, 26/26 on the larger model with the Week 2 checks).

### Use the MCP server elsewhere

The MCP server is also exposed at `http://localhost:8000/mcp` (Streamable HTTP), so any MCP client can use the tools, and MCP Apps hosts can render the cards.

## Code tour: one message, start to finish

1. `web/app.js` posts the shopper's text to `/api/chat` (`app/main.py`).
2. `ShoppingAgent.run()` (`app/agent.py`) starts a trace and runs the LangGraph graph with `TraceCallback` attached.
3. The graph's **planner** node makes one small LLM call and returns 1–3 steps (`discovery`, `orders`, `support` or `general`) plus lasting facts for memory.
4. The **handoff** node runs each step's specialist in turn. A specialist is a ReAct agent: it loops LLM → MCP tool → LLM, using only its own tools from `AGENT_TOOLS`. Before every LLM call the **context builder** assembles what it sees; every tool call goes through the **tool wrapper** (budget, schema check, confirmation for writes, retries, untrusted output).
5. Each tool call goes to the MCP server (`mcp_server/server.py` → `store.py`). Tools with a UI also return a `ui://` card.
6. `chat()` collects the replies, the tool calls and the cards (or the pending confirmation question), runs the grounding check, saves the episode and flushes the checkpoint to disk. The page renders the cards in sandboxed iframes (`web/app.js` is the MCP Apps host).
7. Every step was recorded as a span. You can see it on `/trace`, in `traces/<id>.json`, and in LangSmith.

The CLI (`scripts/ask.py`) and the evals (`evals/run.py`) call the same `ShoppingAgent.run()`, with the MCP server in-process.

## Project layout

```text
app/
  agent.py        planner + handoff + specialist agents (LangGraph), MCP tool wrapper, confirmation, run() = one traced turn
  harness.py      budget, tool hardening, guardrails, fault injection, mark() = a harness span on the trace
  context.py      context builder: retrieve → rank → resolve → assemble before every LLM call
  memory.py       file-based checkpointer + semantic / episodic / procedural memory, skills loader, chat log + consolidation
  prompts.py      loads prompts/*.txt (fills {{shared}} and startup slots)
  tracing.py      what a trace is: spans, summary, saved to traces/, text rendering for the CLI
  trace_callback.py  LangGraph events → spans (planner, agent, LLM + cost, tool, MCP, UI card)
  main.py         FastAPI: pages, /api/chat, /api/traces, /api/memory (+ /consolidate), card proxy endpoints, mounts MCP at /mcp
mcp_server/
  server.py       MCP tools; visual tools are bound to ui:// card resources
  store.py        mock store adapter: catalog, cart, orders, policies (saved to memory/store.json)
  ui/             cards: product_grid, compare, cart, orders (+ shared bridge and style)
prompts/          one system prompt per agent (planner, discovery, orders, support, general) + _shared.txt, playbooks.json
skills/           procedural memory as SKILL.md files (name, description, agents, trigger words, steps): gift-finder, budget-shopper, return-helper
memory/           (created at run time, gitignored) checkpoints, store state, per-shopper profile, episodes and chat log
docs/Architecture.md  the whole architecture
web/              store page + MCP Apps host (index.html, app.js), trace page (trace.html, trace.js)
data/products.json  2000 products from Amazon Reviews 2023 metadata
scripts/build_catalog.py  rebuilds the catalog from the raw dataset
scripts/ask.py    run the agent from the terminal and print the trace
raw_loop/         agent.py: the same agent as a plain Python loop, no framework; ask.py runs it
evals/            cases.json (dev), heldout.json, run.py (runner), graders.py (code checks), judge.py + judge_rubric.txt, labels.json, report.py, results/
EVALS.md          what is measured, baseline vs final, known gaps
```

`raw_loop/` has the same agent as a hand-written loop with no framework (router + specialists over the OpenAI chat API, same MCP tools and trace), kept for comparison: `uv run python raw_loop/ask.py "show my cart"`. See [DECISIONS.md](DECISIONS.md).

## Data

**Source:** [Amazon Reviews 2023](https://amazon-reviews-2023.github.io/) by McAuley Lab, UC San Diego, the public dataset on Hugging Face at [McAuley-Lab/Amazon-Reviews-2023](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023). Only the **product metadata** files (`raw/meta_categories/meta_<Category>.jsonl`) are used: title, store/brand, price, average rating, rating count, features, description and image URL. No reviews and no customer data.

> Hou et al., *Bridging Language and Items for Retrieval and Recommendation*, arXiv:2403.03952 (2024).

**Catalog:** 2,000 products, 100 from each of 20 categories (Gaming, Electronics, Books, Pet Supplies, Grocery and so on), kept if they have a price of $3–500, at least 10 ratings, at least 2 features and an image. One file, `data/products.json` (about 1.7 MB). Images are links to Amazon's CDN, not stored. Stock levels are made up. To rebuild: `uv run python scripts/build_catalog.py <raw-dir>` (download command in the script).

Orders and the cart are mock data, saved to `memory/store.json` so they survive a restart (delete the folder to reset).

## Status

- **Week 1 (done):** routing + 3 specialists on LangGraph, 12 MCP tools, 4 UI cards, memory per chat, store page, trace page + CLI trace + LangSmith, step limit, 15-case golden set (each turn's eval result is also saved on its trace), hand-written raw loop for comparison (`raw_loop/`).
- **Week 2 (harness, done):** plan + handoff for multi-intent messages; tool hardening (schemas, timeouts, retries, error envelope, fault injection); context builder; semantic, episodic and procedural memory on disk; budget (LLM / tool / cost caps, loop detection); guardrails (confirm writes, untrusted tool output, grounding, memory write guard); retrieval gate, consolidation every 6 exchanges and SKILL.md skills; every harness event on the trace; 26-case golden set with failure categories, cost and latency, and a Week 1 baseline on the same set (9/26 → 26/26).
- **Week 3 (evals, done):** 60 cases (42 dev, 18 held-out), five dimensions, trajectory checks, LLM judge, 3-run baseline, weakened agents, three measured improvements (dev 87% → 94%, held-out 17/18).
