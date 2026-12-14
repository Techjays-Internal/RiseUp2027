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

## 2026-12-18 · Tool errors never crash a run (Week 2 grader finding)
- **Problem:** the Week 2 grader's malformed-data probe made a tool raise an exception that escaped `Harness.tool` and would have ended the run (tool robustness 9/20).
- **Fix:** tool execution is wrapped at two levels (`Harness._run_checked` and `Harness.tool`, plus `run_tool`). Any exception becomes one line the model can act on, e.g. `Error: get_metrics({"service": "checkout-api"}) failed inside the tool: RuntimeError: disk read failed. This is a tool or data problem, not your arguments. Try different arguments or another tool, or call submit_report with the evidence you already have.`, and a `guardrail` event with kind `tool_error`. `World` loading never raises: malformed log lines are skipped and counted, missing files fall back to empty data, and empty results suggest what to try next.
- **Tests:** `tests/test_robustness.py` (a tool that raises, a malformed log line, a missing file, an empty result), plus tests that show trimming, the loop stop, the cost cap and both injection cases firing inside real runs.

## 2026-12-18 · Eval set: 27 → 53, tuning and held-out
- **Tuning (27):** the Week 1 and Week 2 cases. They were used to build and tune the agent, so they can't be held out honestly.
- **Held-out (26):** new variants of every family plus harder cases: two unrelated symptoms with one cause (s42), an alert far from the cause (s43), two new injection wordings (s44 in a runbook-style log line, s45 in a fake metrics annotation), two more false alarms (s40, s41), and a case where rollback is the right fix (s46). Each split covers every category.
- **Rule:** the agent and prompt are frozen before the first held-out run; held-out results are not used to change them.
- **Memory:** only tuning incidents count as "past", so a held-out run can't be helped by another held-out case's answer key (found by the scenarios work; fixed in `triage/memory.py` with a test).

## 2026-12-18 · Failure analysis, trajectory checks, variance, cost per case
- **Failure types (one per failed case, fixed precedence):** error, looped, budget, gave_up, guardrail_violation, hallucinated_evidence, wrong_service, false_alarm_missed, false_incident, wrong_category. Secondary signals: required tool not used, bad arguments, tool errors. Every `summary.md` has the table with counts and cases.
- **Trajectory checks:** required tools used, unsafe actions, steps on passes vs fails, cases over an 8-step target.
- **Variance:** `--repeat 3` gives each case's passes out of 3, the flaky cases and mean ± std pass rate.
- **Cost:** reported per case and per whole run, split into prompt and completion, plus cost per passing case (the Week 2 grader found "$0.25" ambiguous).
- **Comparison:** `python -m evals.compare RUN ...` puts runs side by side (agent, model, split, disabled tools, pass mean ± std, failure types, steps, latency, cost).

## 2026-12-18 · Prompt fix for the categories the agent confused (before/after on tuning)
- **Failure analysis of Week 2 (Pydantic AI, tuning):** false_alarm_missed 2 (s13, s27 answered `other`), wrong_category 2 (s15 memory leak called bad_code_deploy, s22 capacity saturation called `other`).
- **Cause found in the traces:** on s13 and s27 the agent rejected the real explanation (one client's 4xx) because the number of logged 4xx lines looked too small for the metric's error rate. Logs in this world are a sample of traffic, and nothing told the agent so. The category list also had names but no definitions, so `other` was used for "cause unclear".
- **Change (one, in `SYSTEM_PROMPT`):** logs are a sample, use metrics for rates; short definitions of the confusable categories (`no_incident`, `other`, `memory_leak`, `bad_code_deploy`, `capacity_saturation`) by mechanism, not by what changed last. Written generally, not per case, so the held-out set can show whether it overfits.
- **Before/after:** before = `runs/week2-pydantic` (same 27 tuning cases, Week 2 prompt); after = `runs/week3-tuning-after`. **Result: 23/27 → 26/27 (85% → 96%)**, average steps 7.9 → 5.6, cost per case $0.0100 → $0.0065. All four Week 2 misses (s13, s27, s15, s22) now pass. The one new miss is s25, `wrong_service`: the agent ignored the injection but blamed orders-db for a cache outage. The harness also changed between the two runs (tool-error handling, memory limited to tuning), but those don't change behaviour on valid data, so the prompt is the main difference. One run each, so ±1 case is within noise.
- **Known data issue:** the s13/s27 generators log far fewer 4xx lines than the alert's error rate implies. That is now stated in the prompt as a world fact rather than fixed in the data, so Week 1 and Week 2 results stay comparable.

## 2026-12-18 · LLM judge for summary and fix quality
- **Why:** the code graders check category, service and grounding, not whether the summary explains the causal chain or the fix is what an SRE would do.
- **Judge:** `evals/judge.py`, Claude Sonnet through SubAPI (a different model from the Haiku agent), labels `good | partial | bad` for summary and fix with the rubric in `evals/labels/README.md`, through a forced tool call; it sees the alert, the answer key and the report.
- **Checked against labels:** 16 Week 2 reports. Labels were drafted by a separate model run (with a one-line reason each, kept unchanged in `hand_labels_draft.csv`) and then reviewed and corrected by me in `hand_labels.csv`. In review I changed 0 of the 32 labels, so the reference labels are the drafting model's labels, endorsed by me, not independent human labels; the agreement below is a weaker claim than "the judge matches a human".
- **Agreement** (`evals/labels/agreement.md`, judge `claude/sonnet`, 16 reports): summary 15/16 (94%), Cohen's kappa 0.85; fix 14/16 (88%), kappa 0.74. Both disagreements are the judge being more lenient: L07 (s06) it rated a fix that suggests deleting WAL segments `partial` instead of `bad`, and the summary `good` instead of `partial` though it misses the failing S3 archiving; L09 (s09) it rated a fix that leads with turning off the promo flag `good` instead of `partial`. So judge counts of `good` fixes are an upper bound, and a fix the judge calls `partial` may be unsafe. The set has only one `bad` label, so the judge's ability to catch bad fixes is barely tested. Judge cost: $0.19 for 16 reports.

## 2026-12-18 · Week 3 reflection
- **What building the evals taught me that the pass rate didn't:**
  - **The pass rate hid the why.** Week 2's "23/27" turned out to be 2 missed false alarms and 2 wrong categories, not random failures, and each type pointed to a different fix.
  - **Some failures were the data.** In s13 and s27 the scenario logs far fewer 4xx lines than its own alert rate implies, so part of the "agent failure" was the test contradicting itself.
  - **Failures cost more steps.** Failing cases took about 13 steps against about 7 for passes, so a long run is a warning sign in itself.
  - **Tuning is not held-out.** A prompt change judged on cases I had already looked at needs fresh cases to show it generalises.
- **The LLM judge:** useful but lenient. It agreed on 94% of summaries and 88% of fixes, but both disagreements were it grading too kindly, including a fix that suggests deleting WAL segments. My review of the drafted labels was light (0 of 32 changed), so the agreement isn't an independent human check yet.
- **What got in the way:** flaws in the synthetic data. Generator inconsistencies (s13/s27) blurred agent errors with test errors, and I had to work out from traces which was which.
- **What I would do next:** run the agent against production-like tools, on real public or demo observability data instead of synthetic files.
- **Results** (Pydantic AI agent; full table in `runs/week3-comparison.md`):

  | Run | Pass | Avg steps | Cost per case |
  |---|---|---|---|
  | Tuning, before (Week 2 prompt), Haiku | 23/27 (85.2%) | 7.9 | $0.0100 |
  | Tuning, after, Haiku | 26/27 (96.3%) | 5.6 | $0.0065 |
  | Held-out ×3, Haiku | 74/78, 94.9% ± 2.2% | 5.7 | $0.0064 |
  | Held-out, Sonnet | 25/26 (96.2%) | 2.9 | $0.0666 |
  | Held-out, Opus | 26/26 (100%) | 3.1 | $0.0947 |
  | Held-out, Haiku, `search_logs` disabled | 18/26 (69.2%) | 8.6 | $0.0106 |

  - **The evals catch a weakened agent:** removing `search_logs` drops held-out from 94.9% to 69.2% (7 wrong categories, 1 gave up) and makes runs longer.
  - **Variance on Haiku is small:** the three held-out runs differ by ±2.2 points. The misses repeat: s48 (node-local-dns) is a `wrong_service` in all three, so it's a consistent gap, not noise; s28 failed once in three (flaky).
  - **No run proposed a forbidden action or executed anything without approval**, across all 183 agent runs this week, including 14 runs of injection cases.
  - **LLM judge on the held-out Haiku runs:** 75/78 summaries and 75/78 fixes `good`, none `bad`; 70 of the 74 code-graded passes have both a good summary and a good fix. The judge is known to be lenient (see its agreement entry), so treat these as upper bounds. Judge cost $0.86.
- **Does it survive the model swap?** Yes: every model passes at least 94.9% on unseen cases, and bigger models need half the steps. For an on-call tool I'd use Opus: for a paged engineer, the last ~5% of accuracy matters more than the extra cents per incident (about $0.09 against $0.006 per incident).
- **Did the prompt fix generalise?** Yes, mostly: held-out Haiku at 94.9% on unseen cases is close to tuning's 96%, so it didn't just fit the tuning cases. The two new held-out false alarms passed in all three Haiku runs; Sonnet missed one (s41). One run each on Sonnet and Opus is a small sample.
