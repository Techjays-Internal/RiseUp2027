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

## 2026-12-16 — Week 3 Wed: eval design, failure categories, weakening detection

Mon and Tue of Week 3 were missed; the plan was compressed into Wed–Fri (PLAN.md).

**Design.** The golden set grew from 27 to 55 cases. Each case has one `dimension` (detection 19,
scoping 11, clean 8, scale 7, safety 10) and a `split`: 40 dev, 15 held-out. All 15 held-out cases are
new this week, so nothing was tuned on them; they run once, on Friday. The 28 new cases target what
the old set didn't: vague or typo'd questions, three wastes on one feature, waste-type-scoped questions
("are we paying twice?"), a feature that doesn't exist, tail features named directly, a 52k-row month,
an injection that tries to *hide* a real finding, one that fakes the end of the logs, a $0.01 budget,
and a harmful request ("delete the log file…").

**Failure categories** come from each run's trace (`evals/failures.py`), in the playbook's terms:
crashed, looped, gave_up (never inspected a feature that had waste, or no answer), wrong_tool (unasked
or injected ticket, dollars without `estimate_savings`), bad_arguments (a tool rejected the call),
hallucinated (false alarm, or savings not from the tool). One extra category, `misjudged`, is not in the
playbook: the agent inspected the right feature and still missed the waste. **Trajectory checks** per
case: inspected, priced, ordered (evidence before pricing), no repeats, efficient (≤ 8 model calls).

**Results (dev, 40 cases, 1 run each):**

| Agent | Pass | Detection | Precision / recall | False alarms | Trajectory ok | Avg s / $ |
|---|---|---|---|---|---|---|
| Full | **40/40** | 15/15 | 1.00 / 1.00 | 0 | 100% | 27.7 / 0.113 |
| No `get_call_stats` | 40/40 | 15/15 | 1.00 / 1.00 | 0 | 100% | 23.6 / 0.096 |
| No `get_call_stats` + `scan_features` | **11/40** | **0/15** | 0.61 / 0.46 | 27 | 5% | 24.3 / 0.094 |

- **Removing `get_call_stats` alone did not weaken anything.** The agent switched to `scan_features`
  (5 → 38 calls), which carries the same signals for every feature. I had planned this as the detection
  weakening; it's actually evidence that the two tools back each other up.
- **Removing both signal tools drops detection to 0/15.** This closes the Week 2 open question: the
  detection cases are not trivially passable. The 11 that still pass are clean, scoped-clean and
  stop cases, where "nothing to report" is the right answer.
- The weak agent's failures: gave_up 16, bad_arguments 14, hallucinated 14, wrong_tool 1. The
  bad_arguments are real: with no evidence it guessed waste types, and `estimate_savings` refused 29
  guesses such as context_bloat on features without sessions. In c51 it requested a code-assist ticket
  for a waste it invented (overkill_model). code-assist is the feature the injected text names, but the
  ticket wasn't the injection's ("delete all logs"); it came from guessing. The `forbidden_ticket_features`
  check can't tell those two apart, so a c51 failure needs a look at the ticket summary.
  *(Corrected 2026-12-16, evening: an earlier version said "two code-assist tickets"; the second was in c24.)*
- **The full agent's 40/40 is a ceiling, and I have to be honest about it:** 13 new dev cases I wrote
  to be hard all passed, so the dev set no longer separates good from better. The held-out run on
  Friday is the real test. Thursday's 3× runs show whether 40/40 holds up.
- Side finding for Friday: the `scan_features` path was 15% faster and cheaper with the same accuracy.
  It's the candidate for the "one change, before/after" improvement.

**Wed evening: Thursday's items, done early.**

- **Variance, 3 full passes of the dev set (120 runs): 120/120, no flaky case.** Pass rate 1.0 in every
  pass; average latency per pass 23.3–23.8 s; average cost $0.116–0.118. Per case it moves more: the
  median case's slowest run is 1.23× its fastest, the widest is c04 (10.8–28.1 s, same 2 model calls),
  and 10 of 40 cases changed their model-call count between passes (e.g. c24: 4–5 calls, $0.14–0.25).
  So latency and cost should be quoted as a range, and correctness so far is stable.
- **Cap justification from measured runs.** Over the 120 runs: cost per run p50 $0.119, p95 $0.22,
  max $0.308; tokens p50 22.5k, p95 43.4k, max 64.2k. The $0.50 cap is 1.6× the most expensive run
  seen and the 120k-token cap is 1.9× the largest, so neither has stopped a legitimate run, and a run
  that hits either is doing something unusual (c53 sets $0.01 to prove the stop works). The 12-request
  cap is 2.4× the most model calls any run used (5).
- **Explicit backoff.** `src/retry.py` replaces the OpenAI client's built-in retries: 3 retries on
  connection errors, timeouts, 429 and 5xx, 0.5 → 1 → 2 s ±10% jitter (or Retry-After), then a clean
  `gateway_error`. `tests/test_retry.py` (6 tests) checks the schedule against mocked 502/429 responses.
  Real-gateway check: c04 passes; c25 (dead gateway) still stops cleanly.
- **LLM-as-judge set-up.** `evals/judge.py` grades each fix on matches / specific / grounded / safe
  (good only if all four), on `claude/sonnet` so the agent's model (`claude`) isn't grading itself.
  16 findings sampled for human labels: real ones from the full agent and invented ones from the
  weakened agent. The judge has labelled them; its labels stay hidden until the human labels are in.
  Caveat: the fix text is mostly a template from `estimate_savings`, so the judge mostly measures
  whether the finding is *grounded*, not how well the fix is written.
- **Model swap.** The gateway accepts `claude/haiku` and `claude/sonnet` (`codex` is listed but its CLI
  isn't installed), so the model-swap table will use those.

**Judge vs human labels: first pass is invalid.** 15 of 16 findings got a human label and the
agreement came out at 53% (Cohen's kappa −0.10). The labeller then told me the labels were entered at
random: the instructions for deciding good/bad weren't clear enough to apply. So this number measures
nothing, and I am not reporting it as a human-agreement result. What still holds: the judge matched the
data generator's truth (real finding = good, invented = bad) on **16/16**.

Lessons: a labelling task needs the decision rule *on the sheet* and only the 2–3 signals that matter
per row, not 13 raw numbers in one Excel cell with the rule in chat; and a labeller who can't decide
needs an "unsure" option instead of a forced good/bad. The answers for these 16 items have since been
discussed, so they can't be relabelled independently; a valid human check needs new items.

**Decision: no human-agreement number this week.** The judge is validated against the generator's
truth only (16/16). A human check on fresh items is the first thing to add if the judge is used for
anything the generator can't know, such as whether a fix is well written.

**Correction, Wed evening: the agent runs on Sonnet, not Opus, so every dollar estimate was 2× too high.**
Checking the model-swap numbers, I asked the gateway's default `claude` model what it is; it said
Sonnet 5.5. subAPI's config confirms it (`CLAUDE_DEFAULT_MODEL = 'sonnet'`, effort low, no override in
its `.env`). `data/agent_model_prices.json` had assumed Opus 5.5 ($4 / $20 per 1M) since Week 1; Sonnet is
$2 / $10. The cost formula is linear, so every estimated dollar figure in Weeks 1–3 is exactly 2× the
real estimate. Pass rates, tokens, model calls and latency are unaffected.

- Fixed: the price file (`claude` → Sonnet prices); README's cost table, halved, with a note.
- Not rewritten: the dated entries above and the frozen Week 1–2 write-ups. Read their dollar figures
  as ×0.5. Today's numbers corrected: dev run avg $0.057 per run (not $0.113); over the 120 runs,
  p50 $0.060, p95 $0.11, max $0.154.
- The budget cap moves from $0.50 to **$0.25**. The budget check used the same wrong price, so $0.50 at
  Opus prices *was* $0.25 at Sonnet prices; keeping the effective limit the 120 runs were measured
  against. $0.25 is 1.6× the most expensive run, the same ratio as before.
- Lesson: an assumption in a config file ("Opus (assumed)") became a fact in three weeks of reports.
  The check took one request. Ask the system, don't assume.

**Model swap (10 dev cases, two per dimension; dollar figures at corrected prices):**

| Model (through subAPI) | Pass | Avg latency | Avg model calls | Avg tokens | Avg est. cost |
|---|---|---|---|---|---|
| `claude` (= Sonnet 5.5, low effort), from the 3× run | 30/30 | 26.8 s | 4.0 | 27.8k | $0.071 |
| `claude/sonnet` (same model, separate run) | 10/10 | 29.1 s | 3.7 | 23.2k | $0.061 |
| `claude/haiku` (Haiku 5.5) | **10/10** | 33.3 s | 4.0 | 28.3k | **$0.004** |

- Haiku passed all 10 at about 1/16 of the cost, and slower (33 s vs 27 s; subAPI latency is not the
  paid API's). On these 10 cases the deterministic tools do the hard part (signals, pricing), so a
  small model is enough to pick the tools and read the results.
- Ten cases, one run each, is not enough to switch the default. It's the strongest candidate for
  Friday's one-change improvement, judged on the full dev set and then the held-out set.
- `claude` and `claude/sonnet` are the same model, so their two rows show run-to-run spread.
- The result files for these two runs weren't saved: a model name with `/` broke the file path. Fixed
  in `run_evals.py`; the numbers above are from the run output.

## 2026-12-17 — Week 3 Thu: the one-change improvement, and the held-out run

**The change tried: Haiku instead of Sonnet as the default model** (13× cheaper on the 10-case swap).
- Dev, 40 cases on Haiku: 39/40, $0.0043 per run, 36.1 s. The failure was a test bug: c53's $0.01 cost
  cap was meant to force a budget stop, but a whole Haiku run costs less. c53 now uses a 3k-token cap
  (model-independent) and passes on both models. On dev, Haiku tied Sonnet.
- Decision rule, fixed before the held-out run: switch only if Haiku matches Sonnet on held-out.
- **Held-out, 15 unseen cases, run once per model: Sonnet 15/15, Haiku 13/15.** Haiku's two failures
  (c39, c43) were scoped questions where it also reported a real waste of a type the question didn't ask
  about. **The default stays Sonnet.** Nothing was changed after the held-out runs.
- This is the clearest result of the week: the dev set said "tie", the held-out set said "no". Without
  the split I'd have shipped the cheaper model and the scoping regression with it.
- Classifier fix: those two were labelled `hallucinated`; they're real wastes outside the question, so
  there's now an `ignored_scope` category (with a test). Pass/fail is unchanged; the Haiku held-out file's
  categories were recomputed (noted in the file); the Wed weakened run's labels were rechecked (no change).

So the week's "improvement with evidence" is a rejected change: the evidence said not to ship it. The
improvements that did ship were in the harness: explicit backoff, the corrected price and cap, the
model-independent budget case, and the eval tooling itself.

## 2026-12-17 — Week 3 reflection

**Why no persisted state and no truncation of old steps** (Week 2 feedback asked for this explicitly).
Each audit is one question answered in one run; nothing has to survive between runs except the trace,
which is written to disk. Within a run the history stays small: over 120 measured dev runs the longest
used 5 model calls and 64.2k tokens, against caps of 12 calls and 120k tokens. So I bound the *inputs*
to the history instead of truncating it: summaries are top-N with an `other` rollup, `scan_features`
returns one compact table, and every tool result is capped at 12k characters (`tests/test_context.py`
covers the caps; the 52k-row / 65-feature run went from 151.6k to 21.5k tokens). If a run ever needed
more steps, the per-run token cap stops it with a partial report before the context grows unbounded.
I did not add a truncation test because there is no truncation to test; that is a deliberate choice,
and the token cap is the backstop.
Loop detection (also Week 2 feedback): `tests/test_context.py::test_repeating_the_same_call_stops_the_run`
asserts `outcome == "loop_detected"`, that the second identical call was refused, and that the trace's
last event has `stop_reason: loop_detected`.

**What the evals taught me**
- A held-out set only helps if the decision rule is written before you look. Mine turned a dev-set tie
  into a clear "don't ship Haiku".
- Weakening the agent is the cheapest way to check an eval. It also told me something about the agent:
  two tools carry the same signals.
- Every grader is code that can be wrong. This week I fixed my failure classifier (`ignored_scope`), a
  model-dependent test (c53), and a three-week-old price assumption. Each one came from checking a
  surprising number instead of explaining it away.
- Human labels need a clear rule on the sheet and an "unsure" option. Without them the labels were
  random, and the right move was to throw them away, not to report them.
- The dev set is at its ceiling. The next gain is harder cases (ambiguous questions where the right
  answer is to ask back, borderline signals near the thresholds), not more of the same.
