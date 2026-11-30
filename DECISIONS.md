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
