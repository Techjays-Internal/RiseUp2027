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
