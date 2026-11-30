# Decision log

Dated choices and the reasons for them. Newest entries at the bottom of each week.

## Week 1: Frameworks

### 2026-12-04: Problem: location → nearby stores → offers booklet

**Options considered:** client-brief estimator, support triage, PR review, text-to-SQL, meeting → tickets,
single-website offers booklet, location-based offers booklet. Notes in [docs/RESEARCH.md](docs/RESEARCH.md).

**Chosen:** location-based offers booklet.

**Why:** The single-website version is close to a fixed pipeline (fetch → extract → render), so the "why an
agent" case is weak. Adding the location makes the work open-ended. The agent has to discover stores,
filter by category, follow pagination, skip broken or missing sites, and judge offers across differently
formatted pages. It also fits the next two weeks. Week 2 has real failure modes to harden (sites down,
malformed pages, prompt injection in page content, a write action to guard). Week 3 has objectively
checkable answers (precision/recall on offer SKUs).

### 2026-12-04: Mock stores instead of live websites

**Options:** scrape live retail sites (JioMart, DMart, Myntra…), a public API (DummyJSON), or mock stores
we build ourselves.

**Chosen:** mock stores (`mock_data/`): 3 locations, 7 stores, 5 HTML sites with planted traps. Live
sites are kept for a final-demo extension only.

**Why:** A survey of 15 retail sites (RESEARCH.md) found most either block automated requests (403) or
render offers with JavaScript behind anti-bot protection. Live offers also change daily, so a golden set
built on them goes stale within a week, and evals need a fixed ground truth. Mock pages let us plant the
cases that matter: fake discounts, expired offers, price increases, BOGO/combo deals, banners, a down
site, pagination and prompt injection. **Trade-off:** mock pages are cleaner than real ones. Markup varies
across the 5 sites (`div`/`li`/`article`, `s`/`del`/`.mrp`) to keep the parsing honest.

### 2026-12-04: LLM access through subAPI

**Required by the bootcamp.** subAPI exposes the Claude Code CLI as an OpenAI-compatible Chat Completions
endpoint on `127.0.0.1:8787`, billed to the CLI subscription. There's no API key: `OPENAI_API_KEY=local-dev`
is a placeholder. Model: `claude` (Sonnet, low effort), the cheapest default on the subscription window.

**Constraints it puts on the design** (all verified today):
- Chat Completions only, so the framework must take an OpenAI-compatible base URL. The native Anthropic SDK
  and the Responses API are out.
- Tool calls are emulated and **arguments aren't validated**, so we validate them ourselves.
- An assistant message with `content: null` is rejected (`400 Only text message content is supported`).
  The raw loop has to send `content: ""`.
- `temperature`/`max_tokens` are rejected unless subAPI runs with `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`.
- About 3–8 s per call (a new CLI process per request), so we keep steps few and do parsing in plain code.

### 2026-12-04: Language and supporting libraries

Python 3.12 + uv. `httpx` + BeautifulSoup for pages, Jinja2 + Playwright (Chromium `page.pdf`) for the
booklet. Playwright is also what a live JavaScript-heavy site would need later, so it's one dependency for
both jobs, with no system libraries like WeasyPrint's Pango.

**Split of responsibilities:** HTML parsing is deterministic code. It reports what the page says
(name, current price, struck price, card text). The LLM decides which stores and pages to read and which
products are real offers. `create_booklet` takes only `store_id` + `sku` and fills in prices from the
fetched pages, so the booklet can't contain an invented price or product.

### 2026-12-04: Raw loop first (no framework)

`src/offer_booklet_agent/raw_loop.py`, about 60 lines: model call → tool calls → results → repeat, with
a max-steps limit (15). It ran the Kakkanad case correctly on the first working attempt (7/7 offers, 5
model calls, 28.6 s).

**What was tedious to hand-roll:**
- **Tool schemas.** Writing JSON Schema by hand for three tools (`TOOL_SCHEMAS`), kept in sync with the
  Python signatures manually. The nested `items` array for `create_booklet` is the error-prone one.
- **Argument validation.** subAPI doesn't validate arguments, so the loop has to catch bad JSON, unknown
  tools and wrong argument names itself, and turn them into messages the model can act on.
- **Message bookkeeping.** Rebuilding the assistant message with its `tool_calls`, then one `tool`
  message per `tool_call_id`. The obvious `msg.model_dump()` broke against subAPI (null content).
- **State and tracing.** Threading the run state and the tracer through every call by hand.
- **Not done at all:** retries with backoff, streaming, structured final output, usage limits by tokens.

### 2026-12-04: Framework: Pydantic AI

**Shortlist, judged against this problem's needs rather than popularity:**

| Need | Pydantic AI | LangGraph | OpenAI Agents SDK |
|---|---|---|---|
| Works with subAPI (Chat Completions, custom base URL) | ✅ `OpenAIChatModel` | ✅ `ChatOpenAI` | ⚠️ defaults to the Responses API (501 on subAPI); needs its Chat Completions model |
| Validates tool args (subAPI doesn't) | ✅ from type hints / Pydantic models, bad args sent back to the model | partly (tool schemas from type hints) | ✅ |
| Structured final output without `response_format` (can't combine with tools on subAPI) | ✅ output via a tool call | manual | ✅ |
| Hooks to trace every model call with tokens and latency | ✅ `WrapperModel` | ✅ callbacks | ✅ tracing processors |
| Boilerplate for a linear tool loop | low | higher (graph, state schema, nodes, edges) | low |
| Explicit multi-step control flow (week 2 guardrails) | via output validators, usage limits, tool approval | ✅ strongest | guardrails |

**Spikes run today:** the raw loop and Pydantic AI (a one-tool spike through subAPI, then the full agent).
LangGraph and the OpenAI Agents SDK were compared on their docs and the subAPI constraints above, **not
spiked**. The playbook asks for two spikes, so a LangGraph spike is still open if a lead wants one.

**Chosen: Pydantic AI.** The deciding reasons are specific to subAPI. It generates and **validates** tool
arguments from Python type hints (subAPI validates nothing), it returns structured output through a tool
call (subAPI can't combine `tools` and `response_format`), and `WrapperModel` gives a single place to trace
every model call. LangGraph's explicit graph is more than a linear tool loop needs this week. It's worth
revisiting if week 2's guards need branching (for example a human-confirmation node). The OpenAI Agents SDK
would work, but against its Responses-API default.

### 2026-12-04: Golden set and eval runner

13 cases in `evals/cases.json` (the 5 README examples plus category filters, landmark alias, two
locations, specific store, store without offers). **Pass** = clean run + booklet created only when
expected + booklet SKUs exactly equal the expected SKUs. The check reads what `create_booklet` received,
**not the agent's summary**. That mattered immediately (next entry).

### 2026-12-04: Output validator after a hallucinated action

**Found by the first eval run:** in `plv_injection` the agent wrote "Booklet created with the 3 offers
above" but never called `create_booklet`. It got the judgement right and skipped the action. A
summary-based check would have passed it.

**Fix:** the framework agent now returns `RunSummary {booklet_created, offers_found, summary}`, and a
Pydantic AI `output_validator` compares it with what actually happened (`RunState.booklet`). On a mismatch
it sends the model back (`ModelRetry`) with a precise message, logged as `output_rejected` in the trace.
The raw loop doesn't have this guard. It would need its own hand-written check, which is another point
for the framework.

### 2026-12-04: Retry on unparseable subAPI output

**Found by the second eval run:** 2/13 cases failed with `502 invalid_provider_output` ("The CLI returned
an invalid function-call response") on the **final** model call, when the agent returned its structured
`RunSummary`. subAPI emulates tool calls by parsing the CLI's text, and occasionally that text can't be
parsed. The baseline run (plain-text final answer) never hit it.

**Fix:** `TracedModel` retries that specific error up to 2 more times (logged as `model_retry`). Any other
error still fails the run. It's narrow on purpose: a blanket retry would hide real problems and waste
subscription allowance.

### 2026-12-04: Week 1 results

| Run | Agent | Pass | Avg latency | Avg tokens/run | Notes |
|---|---|---|---|---|---|
| 1 (baseline) | Pydantic AI, text output | 12/13 | 21.4 s | 17,771 | `plv_injection`: claimed a booklet, never created it |
| 2 | + structured output + validator | 11/13 | 24.1 s | 24,214 | 2× `502 invalid_provider_output` |
| 3 | + retry on 502 | **13/13** | 23.1 s | 23,877 | no retries or rejections fired |
| 4 | raw loop (same prompt, same tools) | **13/13** | 20.6 s | 16,951 | |

Result files are in `evals/results/`. **Caveats, stated honestly:**
- In run 3 neither new guard fired. The original hallucinated-action failure is intermittent, so 13/13
  doesn't prove the fix. The validator is proven offline instead: `tests/test_offline.py` replays the
  failure with a scripted model and checks that the claim is rejected and corrected.
- One run per configuration. Variance between runs is unmeasured (that's week 3: 3× runs).
- The raw loop also scores 13/13, so this golden set can't yet tell the two apart. It needs harder cases.

### 2026-12-04: Reflection: what Pydantic AI made easy, and what got in the way

**Made easy:**
- **Tool schemas and argument validation for free.** Three type-hinted functions replaced about 40 lines of
  hand-written JSON Schema, and bad arguments go back to the model automatically. This is the gap subAPI
  leaves open.
- **Structured output plus an output validator.** That turned "the agent claimed something it didn't do"
  into a one-function guard with an automatic retry. The raw loop has no equivalent short of writing it.
- **One wrapping point for tracing.** `WrapperModel` saw every model call, with usage already parsed.
- **Testability.** `FunctionModel` made it possible to replay an LLM failure deterministically, offline.
- **Step limits.** `UsageLimits(request_limit=…)` instead of a hand-counted loop.

**Got in the way:**
- **More tokens and time.** About 41% more tokens per run than the raw loop (23.9k vs 17.0k) and about 12%
  slower. Part of that is the structured-output tool schema and its retry prompts, resent on every call
  because subAPI is stateless.
- **Structured output through emulated tool calls is fragile on subAPI.** It's where the
  `invalid_provider_output` errors appeared. The framework assumes native function calling.
- **Version drift.** Pydantic AI 2.x differs from older docs and examples (validator retries arrive as a
  tool return, not a retry prompt), so there was some reading of installed source.
- **Less visible message flow.** In the raw loop every message is in front of you. In the framework you need
  the trace to see what was actually sent.

**Verdict:** we keep Pydantic AI. The guards it enables matter more in week 2 than the token overhead does
now. The overhead is noted as a target for week 2's cost work.
