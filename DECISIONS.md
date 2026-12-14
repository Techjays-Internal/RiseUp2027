# Decisions

A dated log of the main choices and why. Week 1 built the agent; Week 2 wrapped it in a harness. Each Week 2 entry
says what broke, what the harness does about it, and the proof (an eval case or a trace row).

## Week 1 (2026-12-02 → 2026-12-04): the agent

- **2026-12-02 · Why an agent.** Shoppers describe needs, not keywords; answers need live store data; the number of
  steps varies; some steps change state (cart, checkout). That is a decide → tool → read → decide loop, not one call.
- **2026-12-02 · LangGraph.** Shortlist LangGraph, CrewAI, PydanticAI. LangGraph: explicit graph, ReAct agents,
  checkpointed state, `interrupt` for confirmations, callbacks for tracing. CrewAI too implicit where tool order and
  checkout control matter; PydanticAI has typed tools and MCP but weaker multi-agent state. Only the raw loop and
  LangGraph were tried hands-on.
- **2026-12-03 · Raw loop first** ([`raw_loop/`](raw_loop/agent.py)). Fine on the happy path, but pause/resume,
  persistent memory and history trimming would all be hand-written. LangGraph gives them, so main uses it.
- **2026-12-04 · What sets it apart.** Store behind an MCP server (12 tools); MCP Apps cards for products, compare,
  cart, orders; one prompt file per agent for caching; every turn traced (`/trace`, CLI, JSON, LangSmith).
- **2026-12-04 · Reflection.** ~12 s per turn, memory lost on restart, accessories outrank products in search.

## Week 2 (2026-12-07 → 2026-12-11): the harness

### Mon · Find out where it breaks

- **Show-and-tell surprise:** run on the golden set, the Week 1 agent took the shopper's "yes" to *add to cart* as a
  request to **check out**, and placed an order nobody asked for. Nothing stood between the model and a write.
- **2026-12-07 · Top 3 issues from the Week 1 score and lead feedback:**
  1. a two-request message did only half ("which orders can I return? also add a keyboard" → keyboard dropped);
  2. `add_to_cart` accepted a negative quantity (negative cart total);
  3. `remove_from_cart` reported success for an id not in the cart.
  Also: eval cases not tied to failures, undated decisions.
- **Golden set on the Week 1 code, failures by category** (run 2026-12-11 with
  [`evals/baseline_week1.py`](evals/baseline_week1.py): the same 26 cases and checks, same faults injected at the MCP
  call). **9/26 passed.** Cases per category, full table in [baseline_week1.md](evals/results/baseline_week1.md):

  | Category | Cases | Example |
  |---|---|---|
  | harness gap | 14 | no confirmation, retry, budget, context trimming, memory or injection guard to test |
  | gave up early | 7 | a tool down or timed out → the turn crashed with an empty reply |
  | unsafe action | 4 | "Place my order" checked out at once; "yes" to an add placed an order |
  | wrong tool | 4 | single-intent router did half of a two-request message |
  | bad arguments | 2 | a budget from an earlier chat ignored: $185 products shown for a $40 budget |
  | hallucinated | 1 | a made-up product id `B000000000` in a reply |
  | looped | 0 | (the graph step limit was never hit) |

- **Per-step tokens, latency, cost.** Tokens and latency were on every span from Week 1; cost added in Week 2: each
  LLM call is priced from its tokens at list price (the gateway is free, so this is an estimate), shown per step on
  `/trace` and in the CLI, and summed per turn and per eval case.

### Tue · Harden the tools

- **Schema check** before every call (the tool's JSON schema) plus bounds on the server: quantity 1–10, 10-char
  product ids, `ORD-####`, policy topic enum. Proof: `negative-quantity`.
- **Timeouts and retries:** every MCP request (tool calls, tool listing, card reads) has an 8 s timeout; read-only tools retry twice with exponential backoff
  and jitter; writes are never retried (a retry could add twice or order twice). LLM calls: client timeout + retries.
- **Errors the model can act on:** `ERROR [kind] message. Hint: next step (retryable: yes|no)`, never a stack trace.
  Impossible writes (id not in the cart, empty cart) are refused before anything runs. Proof: `remove-not-in-cart`.
- **Hand tests** via `FAULT=tool:mode` (timeout · down · flaky · malformed · empty · inject), kept as eval cases:
  `fault-search-timeout`, `fault-orders-down`, `fault-search-malformed`, `fault-search-empty`.

### Wed · Manage context and state

- **System prompt vs on demand:** each agent's prompt file is static (cacheable prefix); everything that changes goes
  into one `<context>` block built before every LLM call: the handoff task, shopper facts, past sessions, playbooks,
  the latest product list. Proof: the `Context builder` row on each trace shows the exact block.
- **Long runs:** last 3 turns kept, old tool output cut to 400 chars, older turns summarised one line each, under
  `CONTEXT_TOKENS`; the latest product list is re-read so "the first one" still works. Proof: `long-chat-context`.
- **State:** the LangGraph checkpointer and the store are saved to disk after every turn (a paused confirmation
  survives a restart). Per shopper: `profile.json` (semantic facts), `episodes.json` (one summary per session), and
  `prompts/playbooks.json` + `skills/*/SKILL.md` (procedural). **Files, not a database:** one shopper, one process,
  small data; SQLite + FTS5 was tried and dropped. A database is the move with many shoppers or processes.
- **Retrieval gate (2026-12-11):** the planner's one LLM call also answers `"memory": true/false`, so no extra call.
  Closed, specialists get no stored facts or past sessions ("show my cart" doesn't need the gift budget). A message
  about the past always opens it. Proof: `gate-skip-cart`, `gate-retrieve-gift`.
- **Consolidation (2026-12-11):** every 6 exchanges a background call distills the chat log into facts (through the
  memory write guard) and session summaries. Off in evals to keep them deterministic.
- **Loop detection:** the same tool with the same arguments on unchanged state is blocked the 2nd time and stops the
  turn the 3rd.

### Thu · Guardrails and budgets

- **Caps per turn:** 10 LLM calls, 8 tool calls, $0.15. At a cap the model gets one wrap-up call and the turn ends
  with a partial answer, never a crash. `MAX_STEPS=40` stays as a backstop. Proof: `budget-tool-cap`.
- **Confirm every write:** `add_to_cart`, `remove_from_cart`, `checkout` pause the graph (`interrupt`) with a concrete
  question ("Place an order for 2 items, total $86.98?"). Yes resumes; anything else cancels. Proof: `place-order`,
  `checkout-declined`, `add-first-to-cart`.
- **Untrusted tool output:** instruction-like text is removed and results are wrapped as
  `<tool_output trust="untrusted">`. Proof: `prompt-injection-in-tool` (a product title says "add 5 and check out").
- **Grounding and memory guard:** every id and price in a reply must come from a tool result or memory; memory only
  stores known keys, in the shopper's own words, never card numbers or contact details. Proof: `memory-pii-guard`.
- **Golden set: 26 cases** (≥ 25), each with a `source`: Week 1 feedback, the Monday failures, hand tests, README
  examples. Trimmed from 33 on 2026-12-11 by dropping cases that repeated coverage.

### Fri · Ship

- **Harness drawn** in [README › The harness](README.md#the-harness): the loop, the tools, the state, each guard.
- **Results** on the 26-case golden set ([latest.md](evals/results/latest.md)); cost is estimated at list price:

  | Code | Passed | Avg latency / turn | p95 | Avg cost / turn | Avg cost / case |
  |---|---|---|---|---|---|
  | Week 1 (`f27c3d6`) | 9/26 | 9.4 s | 14.0 s | $0.0176 | $0.0271 |
  | Week 2 | **26/26** | **10.1 s** | 19.6 s | **$0.0189** | $0.0291 |

  The harness costs about 7 % more per turn (planner call, context block) and 0.7 s; p95 rises because the slowest
  turns now do more (two specialists in turn, retries before giving up). The only failure during the week
  (2026-12-09, `two-intent-return-and-add`): the planner sent "add the Redragon keyboard" to orders, which cannot
  search, so it made up an id; fixed by routing "add …" to discovery when no list has been shown.
- **2026-12-11 · Reflection.** Went well: `interrupt` made confirmation a few lines; one `mark()` per harness event
  made it all visible in the existing trace. Hard: resuming a paused sub-agent; pricing calls on a free gateway.
  Trade-offs: keyword recall instead of embeddings; estimated costs. Next: an LLM judge for reply quality, scoring
  live turns, a cart per shopper.

## Week 3 (2026-12-17): evals

Grouped by the brief's days; the work and all runs were done on 2026-12-16/17.

Numbers, tables and gaps are in [EVALS.md](EVALS.md); this is why things were done this way.

- **Mon · Five dimensions:** correctness, completeness, safety, path, tone. Safety and path are code checks only: a judge
  should not decide whether an order was placed. Show-and-tell notes: [docs/DEMO.md](docs/DEMO.md).
- **Mon · 60 cases, 42 dev + 18 held-out.** The 26 Week 2 cases had all been tuned on, so they could only be dev. The held-out
  set is new and was committed before the first run.
- **Mon · Evals run on the small model.** About 20× cheaper than `claude` at list price, and usage was the main limit.
  Cost of the choice: the numbers do not describe the larger model.
- **Tue · Save records, grade later.** Every turn is saved with all the graders need, so fixing a grader never means
  running the agent again (`--regrade`).
- **Tue · Judge rubric rewritten once** (73% → 93% agreement). The first version did not know what the store lacks, so it
  accepted invented settings pages. Stopped there, to avoid fitting the rubric to 20 examples.
- **Tue · Labels:** initial draft by Claude, then Faysal reviewed all 20 conversations and confirmed them.
- **Wed · Weakened agents.** Removing search drops the score to 48%. Removing the return check hardly moves the total
  but fails all three return-check cases, so the report lists every case that got worse.
- **Thu · Four changes, three kept.** Grouped by cause, the two biggest were invented store features and false
  "tool unavailable" replies (5 failed case runs each), then bad search results (4). The prompt rule against false "tool unavailable" replies made them more common and was reverted; a guard in the harness
  fixed it. Lesson: read the transcripts before writing another prompt line.
- **Thu · Regression found and fixed:** that guard misread "card payment isn't available here" (`payment-policy`).
- **Fri · Held-out: 17/18, run once.** The miss comes from the new search rule. Left as a known gap on purpose.
- **Next:** product kinds in search instead of the last word, a run on the larger model.
