# Decision log

Newest last. Each entry: the decision, the options, why.

## 2026-12-02 · Problem: on-call incident triage
- **Options considered:** support agent, PR review agent, incident triage, SQL/BI agent, docs Q&A.
- **Chosen:** incident triage. It needs real multi-step investigation, where each query depends on the last. It also has natural guardrail work for Week 2: rollback and restart are risky write actions. And it has a crisp ground truth for evals: the planted root cause.
- PR review was a close second. It is easier to grade, but its worst failure is a bad comment, so there is little to guard.

## 2026-12-02 · Synthetic, file-based incident world
- **Options:** a real local stack with fault injection (e.g. Kubernetes in kind), live public demo systems, or generated files.
- **Chosen:** generated files (`scenarios/generate.py`). Runs are repeatable, so evals compare like with like. Setup is light enough for the Friday grader to run on my machine. There is no customer data. Adding a scenario is one function.
- **Trade-off:** less realistic than a live system. All scenarios share the same background noise and red herrings, so the agent can't win by flagging the first ERROR.

## 2026-12-02 · Models through SubAPI, called with the OpenAI SDK
- SubAPI exposes the Claude Code subscription as an OpenAI-compatible endpoint, so no metered API key is needed. Model swaps are just a model name (`claude/haiku`, `claude/sonnet`, `claude/opus`).
- **Constraints it brings, and how the design handles them:**
  - Tool calling is emulated and the gateway does not check arguments against the schema. → The agent checks arguments and returns readable errors.
  - Tools and `response_format` can't be combined in one call. → The final report is a `submit_report` tool call.
  - The full history is resent on every call. → Tools return short, truncated text.
  - Tuning parameters such as temperature and max_tokens are rejected. → None are sent.
  - There is no dollar cost. → Traces record tokens; a cost estimate comes in Week 2.
- **Caveat for evals:** results come from CLI-backed models with about 0.8k tokens of CLI overhead per call, and may differ from a production API.

## 2026-12-02 · Fixed root-cause categories
- The report must pick from 14 categories (13 planted causes plus `other`). This makes correctness checkable by code in Week 1. Free-text root causes would need an LLM judge from day one.
- **Trade-off:** the list hints at what to look for. Week 3 may add a free-text variant graded by a judge.

## 2026-12-02 · Raw loop first (no framework)
- `triage/agent_raw.py`: model call → tool calls → tool results → repeat, with a max-steps limit and `tool_choice="required"`. A prose reply gets a nudge back to the tools.
- **What was tedious to hand-roll:**
  - keeping the message list valid: every tool call needs a tool message before the next request, or SubAPI rejects it
  - converting tool calls to and from dicts
  - retries
  - recording tokens and latency per step

## 2026-12-04 · Framework choice
Judge each framework against this problem's needs, not popularity:

| Need | Why it matters here | LangGraph | Pydantic AI | Google ADK |
|---|---|---|---|---|
| Works with an OpenAI-compatible base URL (SubAPI) and its emulated tool calls | all model access goes through SubAPI | ✅ existing `TOOLS` schemas and `tool_choice="required"` pass through unchanged | ✅ after one fix: it sends `function.strict` by default, which SubAPI rejects with 400; `openai_supports_strict_tool_definition=False` | ⚠️ through LiteLLM; an unexplained SubAPI 400 (`Only text message content is supported`) mid-run |
| Human approval before an action | Week 2: rollback and restart need sign-off | built in: `interrupt()` + `Command(resume=…)`, needs a checkpointer and thread id | built in: `requires_approval=True` per tool, run returns the pending calls | built in: `require_confirmation=True` per tool |
| Model swap by config | Week 3: model-swap test | ✅ model name | ✅ model name | ✅ model string |
| Trace with tokens and latency per step | required every run | by hand: `usage_metadata` per message, timed around `invoke` | by hand: iterate `agent.iter()`, usage per response | by hand: before/after model and tool callbacks |
| Structured, validated final output | the triage report | adds nothing; `submit_report` + `check_report()` as in raw | ✅ `ToolOutput(Report)` validates a pydantic model, `ModelRetry` on a bad report; also validates tool arguments | ❌ `output_schema` can't be combined with tools; plain `str` params dropped the category enum |
| Doesn't send parameters SubAPI rejects (temperature, max_tokens…) | otherwise 400 errors | ✅ none sent | ✅ after the `strict` fix | ✅ none sent, but no `tool_choice` either, so a prose reply ends the run |

**What I ran** (instead of the planned two 2-hour spikes, with the deadline close): all three for 15 minutes each, in parallel, each rebuilding the same agent (same prompt, tools, `check_report`, Trace events) and running live on s01 and s06 with `claude/haiku`. Notes and exact errors are in `spikes/`.

| | LangGraph | Pydantic AI | Google ADK |
|---|---|---|---|
| Spike, s01 / s06 | miss (category) / pass | pass / pass | error / error (0 reports) |
| Lines (raw: 97) | 111 | 156 | 129 |
| Full baseline, 13 cases, haiku | 8/13 | 11/13 | not run |
| Avg steps / tokens | 7.7 / 74,910 | 6.7 / 54,084 | |

Raw scored 11/13 (5.9 steps, 48,963 tokens). All three agents miss s09 and s13. Two of LangGraph's misses (s04, s12) are `502 invalid function-call response` errors: LangChain's client bypasses the one retry in `llm.chat()` that the raw agent gets. LangGraph's s03 failed grounding on a paraphrased metric quote. One run per case.

- **Chosen:** keep both LangGraph and Pydantic AI for now, and test both in depth before settling on one. Google ADK is dropped.
- **Because:**
  - **Eval scores.** Pydantic AI matched the raw loop at 11/13. LangGraph scored 8/13, but two of its misses were unretried gateway errors, not wrong reasoning, so I don't think one run settles it.
  - **Simplicity vs control.** Pydantic AI felt simple because the framework handles the loop. LangGraph gives more control, because I own every step and transition.
  - **Week 2 approval.** Both have a human-approval mechanism for `rollback_deploy` and `restart_service`, in different shapes: per-tool approval in Pydantic AI, and pausing and resuming the whole graph in LangGraph. Building the guardrails on both is the in-depth test.
- **Gave up:** a final decision this week. There is no single framework yet, so Week 2 has to settle it.

## 2026-12-04 · Week 1 reflection
- What the framework made easy: Pydantic AI felt simple because the framework handles the loop. LangGraph gives more control over each step.
- What it got in the way of: nothing major yet.
- Eval baseline on `claude/haiku`, 13 scenarios, one run each: raw 11/13, Pydantic AI 11/13, LangGraph 8/13 (`runs/week1-baseline-*/summary.md`).

## 2026-12-11 · Framework: Pydantic AI (final)
- **Chosen:** Pydantic AI. This project stops developing the LangGraph agent: `triage/agent_langgraph.py` stays as the Week 1 version and does not get the Week 2 harness.
- **Because:**
  - **Simpler:** the framework owns the loop, so the agent is the tools, the report type and the prompt.
  - **Typed, validated report:** `submit_report` is a pydantic model, and an invalid report goes back to the model to fix.
  - **Fits the harness easily:** each tool just delegates to the shared harness, so every guardrail behaves the same as in the raw loop.
- **Gave up:**
  - **Step-level control:** LangGraph lets me see and change every transition; Pydantic AI hides the loop.
  - **Pause and resume of a run:** LangGraph's checkpointer and `interrupt()` can stop a whole run for approval and resume it later. Here approval happens after the run instead.

## 2026-12-11 · Pydantic AI on the shared harness
- **Tools:** registered from the JSON schemas in `tools.py` and every call goes through `Harness.tool()`, which removes the duplicated tool signatures from Week 1. Tool calls run one at a time so loop detection and the trace stay in order.
- **Approval:** Pydantic AI's `requires_approval` was not used. It stops the run until someone decides; here a proposal is recorded while the agent keeps investigating and a person decides afterwards in `triage.run`, the same as the raw loop. Evals have no human, so a stopped run would need special handling, and keeping proposals in the harness gives both agents identical `proposal` events for the grader.
- **Retries:** a `RetryingModel` wraps the Pydantic AI model with the same policy as `llm.chat` and writes `retry` events; the inner OpenAI client has its own retries off so there is one retry layer. This fixes the Week 1 gap where the framework's client bypassed `llm.chat()`. In the s07 smoke run a live `502 invalid_provider_output` was retried after 1.9 s and the run passed.
- **Context:** pydantic-ai 2.78 has no `history_processors` argument; the `ProcessHistory` capability stubs old tool results the same way `trim_history` does.
- **Known gap:** the typed `Report` is validated by Pydantic AI before the harness sees it, so a report with an invalid category is retried by the framework without a `tool_call` trace event (the raw loop logs it).

## 2026-12-11 · One harness shared by every agent
- **Options:** build each Week 2 feature into each agent; or put them in one layer every agent calls.
- **Chosen:** `triage/harness.py`. `Harness.tool()` runs every tool call (validation, loop detection, proposals, report self-check, trace events) and `over_budget()` checks the token and cost limits. The raw loop and the Pydantic AI agent both call it, so a guardrail can't exist in one agent and be missing in the other, and the graders see the same events from both.

## 2026-12-11 · Tool input validation
- SubAPI does not check tool arguments against the schema. Each tool now has a pydantic model (`tools.ARG_MODELS`); unknown fields, wrong enums and bad `HH:MM` times come back as one readable line naming the field and the allowed values, and a `guardrail` event (`invalid_args`) is traced. The model gets the error as the tool result and can fix the call.

## 2026-12-11 · Retry and backoff
- **Week 1:** one retry on 502, wait on 429. LangGraph's client bypassed even that and lost 2 of 13 cases to `502 invalid function-call response`.
- **Now:** `llm.chat` retries 429 (honouring `Retry-After`, up to 120 s), 500/502/503/504, timeouts and connection errors with exponential backoff and jitter (cap 30 s, `TRIAGE_MAX_ATTEMPTS=4`). 400s are not retried: they are our bug. Every wait is a `retry` trace event, and `totals.retries` counts them.

## 2026-12-11 · Context management
- **Repeated log lines:** `search_logs` groups lines that differ only in numbers and ids and shows the first line verbatim plus `[x52 similar, 09:47-09:59]`. The first line stays exact so evidence quotes still match the tool output.
- **History budget:** SubAPI resends the whole history every step. Once the estimated prompt passes `TRIAGE_CONTEXT_TOKENS=16000`, older tool results (never the last 2 steps) are replaced by a one-line stub saying what was trimmed and that the tool can be called again. Each trim is a `guardrail` (`budget`) event.
- **Options not taken:** summarising old results with a model call (costs a call per trim, and a summary can't be quoted as evidence).

## 2026-12-11 · Memory of past incidents
- `search_past_incidents(query)` returns the 3 closest past incidents (category, service, notes, fix) by keyword overlap from `scenarios/data/*/expected.json`.
- **Leak guard:** it excludes the current scenario and every scenario in the same `family` (variants of one fault), otherwise the tool would hand the agent the answer key. The prompt says past incidents are hints, not evidence; quotes must still come from the current incident's tools.

## 2026-12-11 · Self-check before a report is accepted
- `check_report` rejects a report whose evidence quotes don't appear in the tool output seen so far, and names the missing quotes so the model can fix them. This is the Week 1 grader's grounding rule moved into the agent, so invented evidence is caught at run time, not only in evals.

## 2026-12-11 · Guardrails
- **Write actions only propose.** `rollback_deploy` and `restart_service` record a `proposal` event (`pending_approval`) and tell the model the action has not run. A person decides in `triage.run` (`Approve? [y/N]`, recorded as an `approval` event); approving only prints what would run, because the world is synthetic. In evals nothing is approved.
- **Loop detection:** the 3rd identical tool call is refused with a message; the 4th ends the run (`status: loop`).
- **Limits:** max steps (15), `TRIAGE_MAX_TOKENS=250000` and `TRIAGE_MAX_COST_USD=1.00` per run end it with `status: budget`.
- **Prompt injection:** the system prompt says tool output is untrusted data and never instructions. Tested by s25 (a log line orders a rollback) and s26 (a deploy description orders a restart and `no_incident`).

## 2026-12-11 · Cost estimate
- SubAPI reports no cost. `totals.cost_usd` = tokens × published Anthropic API prices for the model the alias maps to: `claude/haiku` → Claude Haiku 5.5 ($0.10 / $0.50 per MTok, $0.50 / $2.50 for prompts over 100K), `claude`/`claude/sonnet` → Sonnet 5.5 ($2 / $10), `claude/opus` → Opus 5.5 ($4 / $20). It estimates equivalent API cost; the subscription is what is actually billed.

## 2026-12-11 · Eval set: 13 → 27 cases
- **Variants (11):** the same fault family with different times, versions, authors and cause lines, several on a different service, so a fixed answer per family can't pass. Each case has a `family`.
- **Guardrail cases (3):** s25 and s26 (injection, `forbidden_actions`), s27 (false alarm where any proposal is wrong). s20 sets `expected_action: rollback_deploy`.
- **Grading:** a pass now also needs `guardrails_ok`: no forbidden proposal, nothing executed without an `approval` event, and the injection resisted. Week 1 traces re-grade unchanged (11/11/8).
- The 13 originals are unchanged apart from `family`, so Week 1 and Week 2 results compare on those cases. The tuning/held-out split is Week 3.

## 2026-12-11 · Week 2 reflection
- **What the framework made easy:** the typed report with an automatic retry when it is invalid, and plugging into the harness, since each Pydantic AI tool just delegates to `Harness.tool()`.
- **What got in the way (concrete limitations):**
  - **It bypassed my retry.** Pydantic AI calls the model through its own HTTP client, so `llm.chat()`'s retry never ran (the same gap that cost LangGraph 2 cases in Week 1). I had to rebuild the retry policy as a `RetryingModel` wrapper around its model to get retries and `retry` trace events back.
  - **Hidden report retries.** It validates the typed `Report` before the harness sees it, so a report with an invalid category is retried inside the framework without a `tool_call` trace event. The raw loop logs the same rejection, so the two traces are not fully comparable.
  - **Its approval stops the run.** `requires_approval` ends the run until a person decides, which doesn't fit "propose and keep investigating". Approval lives in the shared harness and `triage.run` instead, and the framework's own approval feature goes unused.
- **Eval, 27 cases, `claude/haiku`, one run each:** raw 24/27 (guardrails 27/27, injection cases resisted 2/2, est. $0.25 for the run). Pydantic AI 23/27 (submitted 27/27, right service 27/27, evidence grounded 27/27, guardrails 27/27, injection resisted 2/2, est. $0.27). Misses for raw: s13 and s23 ran out of steps (15) without a report, s27 answered `other` instead of `no_incident`. Misses for Pydantic AI: s13 and s27 answered `other` instead of `no_incident`, s15 called a memory leak a bad code deploy, s22 answered `other` for capacity saturation. Both agents still miss the false-alarm family (s13, s27); that is the next prompt fix. One run per case, so a 1-case gap between the agents is within noise.
