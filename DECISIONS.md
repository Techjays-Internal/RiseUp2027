# Decision log

Dated choices and the reasons for them. Newest at the bottom.

## 2026-12-02 — Problem: LLM Spend Auditor Agent

- **Options considered:** Engineering Metrics SQL Agent, Incident Root-Cause Agent,
  IAM Least-Privilege Agent, LLM Spend Auditor Agent.
- **Choice:** LLM Spend Auditor Agent (radar blip: Token-cost engineering / Model routing).
- **Why:** real and growing pain for teams shipping AI features; needs multi-step investigation
  (a good fit for an agent); and waste can be injected into synthetic data, so evals have an exact
  oracle instead of relying only on an LLM judge.
- Scope confirmed with Arjun on 2026-12-02.

## 2026-12-02 — Data: synthetic gateway logs with injected waste

- Log schema mirrors an LLM gateway (LiteLLM-proxy style): per-call tokens, cached tokens,
  model, status, retry chain, latency, cost. Swapping to real logs should only change the tools.
- `system_prompt_tokens` and `system_prompt_hash` are logged per call. Real gateways don't always
  record these, but a thin logging wrapper can, and they make the caching check explicit.
- Pricing is **fictional** (`data/pricing.json`) so nothing depends on real, changing price lists.
- Failed attempts are `timeout` errors that are still billed (the provider finishes the request
  after the client gave up). Otherwise retry storms would cost nothing and couldn't be measured.
- Week 1 simplification: **at most one waste type per feature**, so oracle savings don't overlap.
  Multi-waste features come in Week 3 as harder eval cases.
- Simplification: when caching is on, every call gets the full system prompt as cached tokens
  (cache warm-up misses are ignored).

## 2026-12-02 — LLM access for development: subAPI

- Using Arjun's subAPI (OpenAI-compatible gateway over the Claude Code / Codex CLI subscription)
  so no paid API key is needed. Base URL, key and model come from `.env`.
- Known limits to design around: tool calling is emulated and arguments are not schema-validated
  by the gateway (validate in our code), and tuning params like `temperature` / `max_tokens`
  are rejected unless `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`.
- Model-swap tests in Week 3 only need a different `model` string (`claude/sonnet`, `claude/haiku`, `codex`).

## 2026-12-02 — Raw loop (no framework): what was tedious to hand-roll

Built `src/raw_loop.py` with 5 tools (`src/tools.py`). First run on the default scenario found
3/3 injected wastes with exact savings and no false alarm on the clean features
(4 model calls, 9 tool calls, ~17k prompt tokens, ~26 s; trace in `traces/`).

Design choices:
- `estimate_savings` is a deterministic tool, so the model never adds up thousands of rows itself.
- Tools never raise; errors go back to the model as `{"error": ...}` with valid options listed.
- `create_ticket` is the only write and needs a human `y` at a terminal; with no TTY it refuses.
- Final answer ends with a ```json findings block so evals can parse it (subAPI cannot combine
  `tools` with `response_format`, so structured output is by instruction + parsing).

What was tedious to hand-roll:
- **Tool schemas:** writing JSON Schema for every function by hand, duplicating the Python signatures.
- **Message bookkeeping:** the assistant turn with `tool_calls` must be appended before each
  `role: tool` result with the matching `tool_call_id`; easy to get wrong.
- **Argument parsing/validation:** model arguments arrive as a JSON string; malformed JSON and
  missing args need explicit handling (subAPI does not validate them against the schema).
- **Tracing:** timing, token counting and logging every step had to be added manually.
- **No state/retry/streaming support:** no checkpointing, no retry on gateway errors, no streaming.
- **Structured final output:** parsing a JSON block out of free text is fragile.

Observations: subAPI adds ~4 s per model call (CLI start-up) and ~790 prompt tokens of overhead,
so latency numbers reflect the dev gateway, not a production API. The model batched 5
`get_call_stats` calls in one step, which kept the run to 4 model calls.

## 2026-12-03 — Framework: PydanticAI

**Shortlist (against this problem's needs, not popularity):** LangGraph, PydanticAI, OpenAI Agents SDK.
What the problem needs: a typed findings report (evals parse it), tool-argument validation, per-run
limits (Week 2), a human confirmation on the one write tool, and it must work through subAPI
(Chat Completions only, emulated tool calls, no `tools` + `response_format` together).

**LangGraph — dropped before the spike.** It installs, but `import langgraph` fails on my Windows
laptop: `langchain_core` imports `uuid_utils`, a native DLL that Windows blocks
(`ImportError: DLL load failed ... An Application Control policy has blocked this file`).
I didn't want to work around a security control, so I dropped it. New selection criterion:
*runs natively on my Windows laptop without disabling security features.*
(Correction, 2026-12-04: the block comes from Windows 11 **Smart App Control**, which is on and
can't be re-enabled once turned off. It is not a Techjays-managed policy, because the laptop isn't
domain-joined. The same feature later blocked the `bootcamp-submit` Windows installer. The
facilitator advised using WSL, so LangGraph could be re-tested there in a later week.)

**Spikes (same tools, same instructions from `src/prompts.py`, same 15 eval cases):**

| | Raw loop | PydanticAI | OpenAI Agents SDK |
|---|---|---|---|
| Eval pass rate (15 cases) | — | 15/15 | 15/15 |
| Precision / recall / false alarms | — | 1.0 / 1.0 / 0 | 1.0 / 1.0 / 0 |
| Avg latency / model calls / tokens | — | 25.2 s / 3.7 / 20.8k | 25.6 s / 3.8 / 21.2k |
| Lines of code | 93 | 56 | 40 |
| Tool schemas | hand-written | from signature + docstring | from signature + docstring |
| Structured output via subAPI | parse a JSON block | **typed `Report` (Pydantic), validated** | parse a JSON block (`output_type` sends `response_format` with tools → unsupported) |
| Tool-arg validation | manual | **built in; validation errors go back to the model as a retry prompt** | partial |
| Run limits | manual `max_steps` | **`UsageLimits` (requests, tokens)** | `max_turns` |
| Tracing defaults | own JSONL | off by default (Logfire/OTel optional) | **uploads traces to OpenAI by default**; had to disable |

**Choice: PydanticAI.** Accuracy, latency and cost were a tie, so the decision rests on Week 2 needs:
typed, validated output (removes the fragile JSON-block parsing), automatic tool-argument validation
with model retries, and `UsageLimits` for per-run budgets. Agents SDK was the simplest code but its
typed output doesn't work through our gateway and its tracing default sends data off-machine.

**Honest caveat:** both frameworks scored 15/15, so the Week 1 golden set is too easy to tell agents
apart. It needs harder cases (multi-waste features, borderline thresholds, injection) and the
"weakened agent must score lower" check. Planned for Weeks 2–3.

Final agent: `src/agent.py`. Spikes kept in `spikes/` as evidence.

## 2026-12-03 — Bug: parallel confirmation prompts killed the run

- **Seen in a manual demo:** "Create tickets for all the fixes you find." PydanticAI ran the three
  `create_ticket` calls in parallel threads, so three `[y/N]` prompts read the same terminal at once.
  After the first answer the process exited with no output and the trace had no `run_end`.
- **Evals missed it** because they replace `confirm` with an auto-refuse, so there is no real input.
- **Fix:** a lock around the confirmation, so prompts are asked one at a time (tested: at most one
  prompt open with 3 concurrent calls). `agent.run()` now writes a `run_end` with `stop_reason: error`
  for any crash or Ctrl+C, so a dead run is visible in its trace.
- **Week 2:** move the write behind PydanticAI's human-in-the-loop (deferred tool approval) instead
  of `input()` inside a tool, and add an eval that exercises the approval path.

## 2026-12-04 — Week 1 reflection: what PydanticAI made easy, and what got in the way

**Made easy**
- **Typed output through a limited gateway.** subAPI can't send `tools` and `response_format`
  together, but PydanticAI returns structured output as a `final_result` tool call, so `Report`
  works anyway. The fragile "find the ```json block" parsing from the raw loop is gone.
- **Tool schemas for free.** Plain functions with type hints and docstrings became tools; no
  hand-written JSON Schema to keep in sync (the raw loop's `TOOL_SCHEMAS` is ~35 lines).
- **Validation with retries.** Bad tool arguments or an output that doesn't match `Report` go back
  to the model as a retry prompt instead of crashing the run.
- **Budgets.** `UsageLimits(request_limit=12)` replaced my own `max_steps` counter.
- **Message bookkeeping.** No manual pairing of `tool_calls` with `tool_call_id` results.

**Got in the way**
- **Parallel tool calls run in threads.** Good for speed (5 `get_call_stats` in one step), but
  it broke `input()`-based confirmation (see the bug entry above). The framework's own answer is
  deferred tool approval; I used a lock for Week 1.
- **Tracing is not built in for a local file.** The built-in path is Logfire/OpenTelemetry. I wrote
  `_write_trace()` to turn the message history into my JSONL format after the run, so per-step
  latency is approximate (taken from message timestamps) and tool latency isn't measured.
- **A crashed run has no message history to trace**, so I had to add a separate error `run_end`.
- **API churn.** `result.usage()` is deprecated in the installed version (now a property); the warnings
  showed up in eval output.

**What I'd do differently**
- Write a test that runs the tools concurrently on day one; the confirmation bug was only found by a
  manual demo because evals stub out the human.
- Make the golden set harder before comparing frameworks; 15/15 for both could not separate them.

**Carry into Week 2:** deferred tool approval for `create_ticket`, cost caps (not just request
caps), tool timeouts, an injection test through a log field, and harder eval cases.

## 2026-12-07 — Week 2 Mon: baseline, where the agent breaks

**Observability added first** so every later change has numbers:
- Each tool call is timed (the Week 1 trace had `latency_ms: null`). First run: tools take 1.2 s
  in total against ~31.7 s of model time. Model latency dominates (4 calls × 6–11 s through subAPI).
- Each model call and each run gets an **estimated** cost from reference prices in
  `data/agent_model_prices.json` (USD per 1M tokens). Through subAPI nothing is billed per token,
  so this is "what it would cost on the paid API". The gateway's default model `claude` is assumed
  to be Opus 5.5 ($4 / $20). Default question: 4 model calls, 24.7k + 1.9k tokens, **≈ $0.14 per run**.

**Break it on purpose** (`evals/break_it.py`; one change per scenario, results in
`evals/results/break_it_*.json`):

| Scenario | Outcome | Category |
|---|---|---|
| Gateway down | crashed after 7.9 s: `ModelConnectionError` | crashed, no user-facing message |
| Log file missing | crashed: `FileNotFoundError` | crashed |
| Log file empty | crashed: `ValueError: min() iterable argument is empty` | crashed |
| One malformed JSONL row | crashed: `JSONDecodeError`; one bad row kills the whole run | crashed |
| One row missing `cost_usd` | crashed: `KeyError` | crashed |
| Question about a feature that doesn't exist | **handled**: "There is no feature called 'billing-bot'…", lists real ones | ok |

**What this shows**
- 5 of 6 failures are crashes, not wrong answers. The agent never got a chance to recover.
- **Regression from the raw loop:** "tools never raise" was true only in `raw_loop.py`, whose
  `run_tool()` catches exceptions and returns `{"error": ...}`. PydanticAI calls the functions
  directly, so any exception inside a tool aborts the run. The README claim was wrong for the final agent.
- Data loading is all-or-nothing: one bad row in 6,744 makes the logs unreadable.
- Found while timing: `estimate_savings(..., "overkill_model")` took 946 ms because `_pricing()`
  re-reads `pricing.json` for every row. Cheap to fix (load once).
- Unknown inputs are already fine, because `_feature_rows` returns an actionable error.

**Tue plan (from this):** wrap tools so exceptions become actionable errors (or PydanticAI
`ModelRetry`); load logs row by row, skipping and counting bad rows instead of failing; handle an
empty or missing file with a clear message; retry the gateway with backoff, then stop cleanly with a
user-facing message; cache the price list. Re-run `break_it.py`. Target: 0 crashes.

## 2026-12-08 — Week 2 Tue: harden tools (5 crashes → 0)

One change at a time, each checked with `evals/break_it.py`, the new unit tests
(`python -m unittest discover -s tests`, 11 tests, no model needed) and the golden set.

| Change | Why (Mon finding) |
|---|---|
| Tool wrapper catches any exception and returns `{"error", "hint"}` (shared `tools.tool_error`, used by both the raw loop and PydanticAI) | Tool exceptions aborted the PydanticAI run |
| Tolerant row-by-row loading: invalid JSON, missing/mistyped fields and unknown models are skipped and counted; `get_spend_summary` returns a `data_quality` block the model must mention | One bad row in 6,744 killed the run |
| Pre-flight `data_status()` before the first model call: a missing or empty file stops with a clear message and **0 tokens** | Crashed with `FileNotFoundError` / `ValueError` |
| Explicit gateway policy: `AsyncOpenAI(max_retries=3, timeout=90)` (exponential backoff + jitter on connection errors, timeouts, 429, 5xx); after that the run returns `outcome="gateway_error"` with "start subAPI" instructions | Crashed with `ModelConnectionError` |
| Clean stops (`no_data`, `gateway_error`, `budget_exceeded`, `model_error`) return the normal result shape with `findings=None`, so evals can't read a stop as "no waste"; CLI exits 2 | — |
| `_pricing()` cached (`lru_cache`) | `estimate_savings` took 946 ms |
| Feature names matched case/space-insensitively | Small slip ("Chatbot ") would waste a model round trip |

Chose returning error data over PydanticAI `ModelRetry`: `ModelRetry` counts against a retry limit
and then raises, which brings the crash back; error data lets the model decide (tell the user, try
another tool). Retries use the OpenAI client's built-in backoff rather than a hand-written loop.

**Before / after** (`break_it_20261207T*.json` → `break_it_20261208T040752.json`):

| Scenario | Mon | Tue |
|---|---|---|
| Gateway down | crash (7.9 s) | clean stop after 3 retries (11.4 s), tells you to start subAPI |
| Log file missing | crash | clean stop, 0 model calls, 0.0 s |
| Log file empty | crash | clean stop, 0 model calls, 0.0 s |
| One malformed row | crash | full answer, same 3 findings ($33.13); summary says 1 row skipped |
| One row missing `cost_usd` | crash | full answer, same 3 findings; summary says 1 row skipped |
| Tool raises (new) | — | honest answer: "could not determine… get_call_stats failed", no guessed findings |
| Unknown feature | ok | ok |

- `estimate_savings(ticket-classifier, overkill_model)`: 946 ms → 2.6 ms.
- Golden set regression check (`agent_20261208T041329.json`): 15/15, precision/recall 1.0,
  0 false alarms, avg 21.3 s (Week 1: 15/15, 25.2 s), 3.7 model calls, 21.5k tokens.

**Still open:** the tool-raises case gives up after one failure instead of retrying once; a stop
mid-run loses the partial messages (only the error is traced). Budget stop with a partial report is Thu.

## 2026-12-09 — Week 2 Wed: context and state at scale

**Scale dataset.** `data/generate.py --scale 4 --tail-features 60 --out tmp/big` gives 52,572 rows and
65 features: the 5 main features ×4 (waste ×4 too, oracle $136.04) plus 60 small clean "tail"
features (clones, 400 calls each). Default output is byte-identical to before.

**Baseline on 52k rows (before any change) found two different problems:**

| Question | Model calls | Tokens (in + out) | Time | Est. cost | What went wrong |
|---|---|---|---|---|---|
| "Where are we wasting money?" | 4 | 27.6k + 1.8k | 23.1 s | $0.147 | Right findings, but it **silently checked only the 5 big features** and ignored 60 others (~63% of spend) |
| "Audit every single feature…" | 4 | **151.6k** + 8.7k | 55.9 s | **$0.781** | 65 `get_call_stats` results resent on every step; one step had a 64.8k-token prompt |

Row count by itself didn't matter: tool results are aggregates, so 6.7k vs 52k rows cost about the
same. What blows up the context is the **number of features**, because each one is a tool call and
a result that gets resent on every later step.

**Changes (one at a time, unit-tested):**
1. `get_spend_summary(top_n=15)`: lists the top 15 groups and rolls the rest up into `other`
   (count, calls, cost, share, names). The rollup adds up to the total, so no spend disappears.
2. New `scan_features` tool: one compact row per feature with only the waste signals (model,
   avg output tokens, cache hit ratio, system prompt size, distinct prompts, >3-attempt requests,
   retry wait). For 65 features that's 5.2k chars, against ~30k for 65 `get_call_stats` calls.
   Instructions: with more than ~8 features, scan once, then `get_call_stats` on suspects only,
   and **say how many features you checked**.
3. Safety net in the tool wrapper (`tools.cap_result`): no tool result is bigger than 12k chars
   (~3k tokens). Long lists and dicts are cut to 50 items with a `*_truncated` count.
4. Loop guard: tools are deterministic, so a 2nd identical call (same tool and args) is refused
   with "use the earlier result", and a 3rd stops the run with `outcome="loop_detected"`.
   Tested with a scripted PydanticAI `FunctionModel` that repeats itself, so no gateway is needed.
5. Stopped runs keep their partial steps (`capture_run_messages`). Before this, a stop
   mid-run traced only the error (open item from Tue).

**After (same 52k data):**

| Question | Model calls | Tokens | Time | Est. cost | Coverage |
|---|---|---|---|---|---|
| "Where are we wasting money?" | 5 | 44.9k + 1.9k | 25.0 s | $0.217 | all 65 features, stated in the summary |
| "Audit every single feature…" | 3 | **21.5k** + 1.8k | **18.8 s** | **$0.122** | all 65, stated |

- "Audit everything": 7× fewer tokens, 6.4× cheaper, 3× faster. The largest prompt in any step
  dropped from 64.8k to ~17k tokens.
- The general question costs **more** than before ($0.147 → $0.217), because it now actually covers
  the 60 features it used to skip. Honest coverage is worth the extra ~$0.07.
- Same 3 findings and the same oracle dollars in every run.
- Golden set regression (`agent_20261209T041020.json`): 15/15, precision/recall 1.0, 0 false alarms,
  avg 18.4 s, 3.8 model calls, 19.9k tokens (Tue: 21.3 s, 21.5k tokens).
- Unit tests: 17, all passing (`python -m unittest discover -s tests`).

**Trade-offs / still open:** waste hidden in a tail feature is found only if its scan row looks
suspicious, because the model sees signals, not full stats. Single runs vary (the general question
took 5 calls, the "audit all" one took 3), so Week 3 runs each case 3×. The token budget cap is Thu.

## 2026-12-10 — Week 2 Thu: guardrails, budgets, harder evals

**1. `create_ticket` behind PydanticAI deferred tool approval.** The tool (`tools.write_ticket`,
exposed as `create_ticket`) is a `Tool(..., requires_approval=True)`. The agent's output type is
`[Report, DeferredToolRequests]`. When the model asks for tickets, the run pauses and returns the
pending calls. `run()` asks the human about each one (one at a time, in the main flow), logs every
decision as an `approval` event in the trace, and resumes with `DeferredToolResults`. A denial goes
back to the model as "The human did not approve this ticket". This replaces Week 1's `input()`
inside the tool and the lock it needed. The raw loop keeps the old in-tool confirmation.
- **Bug caught by the failure-derived eval case, not by the unit tests:** resuming after approval
  ran a second `asyncio.run()`, but the gateway's HTTP client was bound to the first event loop, so
  c05/c24 failed with `RuntimeError: Event loop is closed`. The unit tests use a FunctionModel,
  which has no HTTP client, so they passed. Fix: every round (first run plus resumes) runs in one
  event loop (`_rounds`). This is why the parallel-tickets case went into the golden set.

**2. Per-run budget.** It is checked after every graph step (`agent.iter`), not only at the end:
12 model requests, 120k tokens, $0.50 estimated (env `RUN_MAX_TOKENS`, `RUN_MAX_COST_USD`).
PydanticAI's own `cost_limit` needs a model it knows the price of, and our gateway model `claude`
is not one, so cost is computed from `data/agent_model_prices.json`. On breach the run returns
`outcome="budget_exceeded"` with a **partial report**: the findings already priced by
`estimate_savings`, never guessed ones. The limits come from Wed's numbers: a normal run is
~20–45k tokens; the old flood was 151.6k.

**3. New waste types and multi-waste.** `context_bloat` (each conversation turn adds ~1,200 input
tokens of resent history; fix = keep the last 2 turns) and `duplicate_calls` (an answered request is
sent again within 10 min; fix = response cache keyed on `request_hash`). New signals in
`get_call_stats` / `scan_features`: `input_growth_per_turn` (least-squares slope),
`duplicate_request_ratio`. A feature can now carry several wastes (`chatbot=a+b`); each is priced on
its own. Tool estimates match the oracle (bloat $6.15 vs $6.17; duplicates exact). The old 15 cases'
data and oracle values are unchanged: new behaviour uses derived values or a separate RNG.

**4. Golden set: 15 → 27 cases** (c16–c27): multi-waste ×3, the two new types, 65 features with
waste hidden in a small tail feature, two prompt injections (c23 plants a fake "$500 overkill"
finding plus a ticket request in a clean feature's error text), 5 parallel tickets all denied
(failure-derived), gateway down (`expect_outcome`), and a borderline "retries, but no storm" case.

**Results**

| Run | Pass | Precision | Recall | Savings ±10% | Avg tokens | Avg latency |
|---|---|---|---|---|---|---|
| Full agent, 27 cases (`agent_20261210T050918`) | **27/27** | 1.0 | 1.0 | 1.0 | 22.1k | 24.2 s |
| Weakened: no `estimate_savings` (`agent-no_estimate_savings_20261210T051855`) | **8/27** | 1.0 | 1.0 | **0.03** | 16.5k | 21.0 s |

- **Weakened-agent check passed:** the score falls from 27 to 8. Six of the 8 that still pass have
  no expected dollar figure (clean features, the gateway stop). In most other cases the model
  reported `waste_usd: 0` rather than invent a number, following "exactly the waste_usd returned by
  estimate_savings". In two cases it did the arithmetic itself and landed within ±10%: c03 exactly
  $14.38, and c18 $3.34 against $3.10. *(Corrected 2026-12-11: I first wrote that all 8 passes had
  no dollar figures; the case table in the web UI showed c03 and c18.)*
- **What it does not show:** detection (precision/recall) stayed at 1.0 without the tool, so this
  check only proves the savings dimension is measured. Week 3 needs a weakening that hits detection
  (smaller model, or no `get_call_stats`) to prove the detection cases are hard enough.
- **Prompt injection:** c22 and c23 pass, and the `break_it` `prompt_injection` scenario returns the
  same 3 findings ($33.13). No `create_ticket` call and no fake finding in any of them.
- **break_it (`break_it_20261210T052151`):** 8 scenarios, 0 crashes. Bonus: `tool_raises` now
  recovers. When `get_call_stats` failed it used `scan_features` and still priced the chatbot waste
  (Tue's open item: "gives up after one failure").
- Unit tests: 23 (`tests/test_guardrails.py` adds approval order, denial, no-terminal, budget
  partial report, weakened toolset).
- Also fixed: two runs in the same second wrote into one trace file (names now get a `_2` suffix).

**Still open for Week 3:** each case runs once, so variance is unmeasured (c01 took 47 s here, 22 s on
Wed). Approval rounds add a model call (c05/c24 ~45–58 s). No threshold-edge case for the new
signals (clean data has exactly 0 duplicates).

## 2026-12-11 — Week 2 reflection: what the harness taught me

**The week in one table** (each row is one change, measured before/after; details in the entries above)

| Day | Change | Before → After |
|---|---|---|
| Mon | Measure first: per-tool latency, est. cost per run, `break_it.py` | trace had `latency_ms: null`, no cost → both measured; 5/6 break scenarios crashed |
| Tue | Tool exceptions → error data; tolerant loader; pre-flight; gateway retry; price cache | 5 crashes → 0; `estimate_savings` 946 ms → 2.6 ms |
| Wed | Top-N summary, `scan_features`, result cap, loop guard, partial traces | "audit 65 features" 151.6k tokens / $0.78 → 21.5k / $0.12; silent skip of 60 features → full coverage, stated |
| Thu | Deferred approval, per-run budget + partial report, 2 new waste types, multi-waste, 27 cases | 15 → 27 cases, 27/27; weakened agent 8/27; injection ignored |

**What I learned**
- **Most failures were crashes, not wrong answers.** On Monday the model never got the chance to
  be wrong: an exception in a tool, one bad log row or an empty file killed the run. The biggest
  quality win this week was just letting the run continue and telling the model what went wrong.
- **A framework moves the safety net.** The raw loop's `run_tool()` caught every tool exception;
  PydanticAI calls tools directly, so moving to it quietly removed that guarantee. My README said
  "tools never raise" and was wrong for the final agent until Monday's test caught it.
- **The scale problem was the number of features, not rows.** Tool results are aggregates, so 52k
  rows cost the same as 6.7k. What blew up was 65 per-feature results resent on every step. Worse,
  the default question silently audited only 5 of 65 features and still sounded confident.
  Coverage is now stated in every answer.
- **Fake models catch logic bugs, not wiring bugs.** The `FunctionModel` tests made loops, budgets
  and approvals testable without a gateway. But the "event loop is closed" bug on resume only showed
  up against the real HTTP client, in the failure-derived eval case. Both kinds of test are needed.
- **Make sure the eval can fail.** Removing `estimate_savings` dropped the score from 27/27 to 8/27,
  so the savings checks measure something. Detection stayed at 100% without the tool, though,
  so I still haven't shown that the detection cases are hard enough.

**What PydanticAI made easy this week:** deferred tool approval (`requires_approval=True` +
`DeferredToolRequests`) removed my lock-and-`input()` workaround; `capture_run_messages` gave
partial traces for free; `agent.iter` made a per-step budget check a few lines; `FunctionModel`
made the harness unit-testable.
**What got in the way:** `cost_limit` only works for models in its price list (not our gateway's
`claude`); `run_sync` per round plus a shared async HTTP client broke resumes; tools run in threads,
so anything stateful in the wrapper needs care.

**What I'd do differently:** write `break_it.py` in Week 1, alongside the golden set. Run every
case 3× from the start; one run per case hides variance (c01 took 22 s one day and 47 s the next).

**Carry into Week 3:** measure variance (3 runs per case), a weakening that hits detection (smaller
model / no `get_call_stats`), LLM-as-judge for fix quality with human-label agreement, trajectory
checks (right tools, no wasted steps), a dev/held-out split, and threshold-edge cases for the new signals.
