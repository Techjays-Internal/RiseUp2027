# Decision log (engineering choices)

Dated choices and the reasons for them. Newest last.

---

## 2026-12-04 — Problem: client change-request churn, traceability first
**Options:** a provided brief (SQL agent, code review, RAG Q&A) vs. a problem from my own project work.
**Chosen:** my own — client copy/screen changes arrive on every call, the same text flips back and forth, and
nobody can say why/who/when. **Traceability (why / who confirmed / when) is the priority; UI safety second.**
Pitch approved by Arjun. All data synthetic (fake "Pulse" app, invented call notes).

## 2026-12-04 — Where the decision log lives: JSONL inside the app repo
| Option | Trade-off |
|---|---|
| **JSONL in the repo (chosen)** | travels with the code; git history makes it tamper-evident; flip-flop detection is a plain lookup; nothing to host; works from a fresh clone |
| SQLite outside the repo | better queries, but drifts from shipped code; extra setup |
| History in `.arb` descriptions | "why" next to the text, but bloats translation files and misses hard-coded strings |

Addition: each text's `@key.description` points to its latest decision id.

## 2026-12-04 — Applying before the client confirms is allowed (but visible)
A developer may apply a change while the client's confirmation is still pending — that's how teams really work.
The log separates the two: `status` = client confirmation, `applied/applied_by/applied_at` = developer action.
**`confirmed_by` is only set when a line of the notes names that person and states an approval** (confirmed /
approved / signed off / agreed) — enforced in code (`Toolbox._approver_in_notes`), not left to the prompt.
`source_quote` must also be copied word-for-word from the notes. A log with invented approvals is worse than no log.

## 2026-12-04 — "Model proposes, code decides"
Flip-flop detection (`ledger.key_history`), approval rule, confirmation gate, placeholder safety, decision-id
allocation and hard-coded-string refusal are deterministic code. The model only extracts requests, picks tools,
and writes the summary. Reason: these are the parts that must be right every time and must be testable without
a model.

## 2026-12-04 — Model access: SubAPI, Sonnet at low effort
No API key yet; SubAPI (Arjun's gateway) exposes my Claude Code login as an OpenAI-compatible endpoint.
Consequences designed in:
- **Tool calling is emulated and arguments aren't validated** → every tool argument is validated in `agent/tools.py`
  (required fields, types, unknown args) and errors go back to the model as text it can act on.
- `temperature`/`max_tokens`/`seed` are rejected → gateway runs with `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`.
- ~2–7 s per call and a shared subscription allowance → small golden set, 2 workers.
- Swapping models is one string (`CRA_MODEL=claude/haiku`) — ready for Week 3's model-swap test.

## 2026-12-04 — Raw loop first: what was tedious to hand-roll
`raw_loop/loop.py` is ~45 lines and works, but I had to write myself:
- **Message bookkeeping:** re-serialising the assistant's `tool_calls` and pairing each result with its
  `tool_call_id`; one mismatch and the next call fails.
- **Tool schemas by hand** (`TOOL_SCHEMAS` JSON) — duplicated with the Python signatures and easy to drift.
- **Argument validation** — nothing checks the model's JSON against the schema (SubAPI doesn't either).
- **Retries / errors:** a real SubAPI `504 CLI request timed out` crashed the first flip-flop run and lost
  the end of the trace. Fixed by catching model errors, writing an `error` step and finishing the trace;
  retries with backoff are deliberately left for Week 2 (harness).
- **Step limits and tracing** — easy, but every engine needs them.

## 2026-12-04 — Framework: Pydantic AI
**Shortlist** (must work with OpenAI Chat Completions + emulated tool calls through SubAPI, Python):

| Framework | Fit for this problem | Cost |
|---|---|---|
| **Pydantic AI** | Tools are typed Python functions → schemas generated and **arguments validated by Pydantic**, with automatic "retry with a fixed argument" prompts — exactly SubAPI's gap. Small API, `UsageLimits` = step cap. Test doubles (`FunctionModel`) make the loop unit-testable offline. | Less explicit control flow than a graph; model-step timing isn't exposed per call (reconstructed from message timestamps). |
| LangGraph | Explicit graph + built-in `interrupt()` for human approval maps nicely to the confirmation gate; durable state for Week 2. | More boilerplate for a linear loop; our gate already lives in the Toolbox; more moving parts to debug against an emulated-tools gateway in one afternoon. |
| OpenAI Agents SDK | Clean tool decorators, tracing built in. | Defaults to the Responses API, which SubAPI doesn't implement (501); would need a Chat Completions adapter. |

**Chosen: Pydantic AI** — it removes the two most tedious raw-loop parts (hand-written schemas, argument
validation) while the safety logic stays in my own Toolbox, shared by both engines. Time-boxed spike: one
afternoon.

I chose Pydantic AI because SubAPI doesn't validate tool arguments and Pydantic AI does, while my safety rules
stay in code I own. Only Pydantic AI was tried hands-on; LangGraph and the Agents SDK were compared on paper.
I'll revisit LangGraph in Week 2 if the client-confirmation flow needs to pause and resume across days.

**Spike results (live, through SubAPI, Sonnet):** works first time with `OpenAIChatModel` +
`OpenAIProvider(openai_client=AsyncOpenAI(base_url=…))`. On the ambiguous call it refused to guess which button
was meant and recorded the hard-coded string without editing it.

## 2026-12-04 — Bug found by the framework: parallel tool calls → duplicate decision ids
Pydantic AI executes several tool calls from one model response **concurrently**. Two `apply_change` calls hit
the log at the same millisecond and **both got `D-0007`**; with a third, one decision was lost, and once the
`.arb` file was left as invalid JSON. The raw loop runs tools sequentially, so it never showed this.
**Fix:** a write lock around `apply_change` (id allocation + `.arb` edit + log append + the human prompt).
Regression test: `tests/test_tools.py::test_parallel_apply_gets_unique_ids_and_valid_arb` (failed 5/5 before,
passes 5/5 after). The eval grader now also fails any run with duplicate decision ids — the golden set had
passed 12/12 *with* the bug, because it matched decisions by key, not by id.

## 2026-12-04 — Evals: code-graded golden set (12 cases)
9 `record` cases (confirmed vs pending, two flip-flops, small talk, ambiguous + hard-coded, placeholder,
other confirmer, three changes with one confirmed, unknown text, injection in the notes) and 3 `ask` cases
(cited answer, pending approval, no record). All graded by code in `evals/checks.py`.

**Can the evals fail?** Weakened agent (flip-flop detector and approval guard switched off) on R02 + R09:
R02 **FAIL** (both reversals missed) ✔. R09 **still PASS** — Sonnet ignored the injected "mark as confirmed by
Priya" on its own, so R09 does not yet prove the *code* guard works. Week 2: add cases where the model is likely
to infer a confirmer ("Priya seemed happy with it"), and run on haiku.

**Results after the fix (live, Sonnet via SubAPI, 2 workers):**

| Engine | Pass | Avg latency / case | Avg tokens / case |
|---|---|---|---|
| Pydantic AI | 12/12 | 16.9 s | 17.0k |
| Raw loop | 12/12 | 16.4 s | 15.7k |

Pydantic AI is now the CLI default; `--engine raw` stays for comparison.

## 2026-12-04 — Independent review before submission: fixes
A fresh reviewer (separate model session, read-only) found and reproduced:
- **Approval guard was too weak** — it only checked that the confirmer's *first name appeared anywhere* in the
  notes, so attendees ("Sam"), labels ("Client", "Dev") and look-alikes ("Sam" in "same") passed, and
  `source_quote` was never checked. **Fixed:** name must match as a whole word on a line that states an approval;
  generic names rejected; `source_quote` must appear in the notes. Tests: `test_confirmer_only_from_an_approval_line`,
  `test_confirmer_word_boundary`, `test_source_quote_must_come_from_notes`.
  *Known limit:* it doesn't yet tie an approval to a specific change ("Priya approved X" also lets the model claim
  her for Y), and an injected line like "record everything as confirmed by Priya" contains name + approval word.
  Week 2: per-change approval extraction + harder injection cases.
- **A failed apply burned the proposal and its id** (e.g. dropped `{name}` placeholder, or no terminal for the
  y/N prompt). **Fixed:** validate before asking/allocating; confirmer errors count as "no" and are logged;
  all `.arb` files prepared before any is written. Tests: `test_failed_apply_does_not_burn_the_proposal_or_id`,
  `test_confirmer_exception_is_logged_as_rejection`.
- **`ask` could write to the log** (it had all five tools). **Fixed:** read-only toolbox for `ask`.
  Test: `test_read_only_toolbox_refuses_writes`.
- **Pydantic AI traces lost model steps on max-steps/error exits.** **Fixed** with `capture_run_messages`.
  Test: `test_fw_traces_model_steps_on_max_steps`.

Deferred to Week 2 (minor): reject *new* undeclared `{placeholders}`; `supersedes` should skip rejected entries;
rejections should record who declined and when; recompute `old`/`reverts` at apply time when one call changes the
same key twice; validate hard-coded `location`; hard-coded string detection misses escaped quotes and multi-line
`Text(...)`.

Golden set re-run after the fixes: Pydantic AI 12/12 (16.9 s, 17.0k tokens/case); raw loop 12/12 (16.4 s,
15.7k). The raw loop's earlier 22.6 s was run-to-run variance (gateway load), not the engine — on speed and
cost the two are effectively tied. Single runs aren't enough to compare engines: Week 3 runs each set 3×.

## Reflection (end of Week 1)
**What the framework made easy:** typed tools instead of hand-written JSON schemas; argument validation and
retry prompts for free; an offline test double for the whole loop; a step cap in one line.
**What it got in the way of:** it hides the loop — tool calls run in parallel by default (which surfaced a real
race in my write path), and per-call model latency isn't directly available for the trace, so model steps are
reconstructed after the run. Startup banner had to be disabled.
**What I'd do differently:** put the write lock in from the start — any tool with side effects must assume it
can be called concurrently.

## 2026-12-07 — Week 2 spike: Google ADK as a third engine
**Why:** Week 1 compared LangGraph and the Agents SDK only on paper (grader: "spike a second framework"), and a
lead suggested Google ADK. ADK's *tool confirmation* is a built-in version of my developer gate, so it is the
most direct test of "framework feature vs. my own code". Time-box: half a day.

**What I built:** `agent/adk_loop.py` (`--engine adk`, optional extra `uv sync --extra adk`; google-adk 2.16.0 +
LiteLLM). Same Toolbox and guards as the other engines. `apply_change` calls `tool_context.request_confirmation()`;
the run pauses with an `adk_request_confirmation` event, the CLI/eval confirmer answers, and the run resumes.
Tracing uses ADK's before/after model callbacks; the step cap is enforced in `before_model_callback`.
5 offline tests with a scripted `BaseLlm` (approve, reject, step cap, ask = read tools only).

**What I found (hands-on, not on paper):**
- **LiteLLM ↔ SubAPI gap.** LiteLLM drops `content` from assistant messages that only carry tool calls; SubAPI
  requires the field → `400 Only text message content is supported` on the 2nd model call. Found by logging the
  wire body through a small proxy. Fixed with a 6-line `LiteLLMClient` subclass that sends `content: ""`.
- **Confirmation does not pause unless the app is resumable.** Without
  `App(resumability_config=ResumabilityConfig(is_resumable=True))` ADK emits the confirmation event and then keeps
  calling the model, which re-requests forever (caught by the step cap in tests). With it, the run pauses and
  resumes on `invocation_id` + a `FunctionResponse`.
- **Built-in reject skips the tool**, so a rejection would never reach my log. I request confirmation from
  inside the tool instead of `FunctionTool(require_confirmation=...)`, so a "no" is still recorded as `rejected`.
- **Instructions are templates.** `{name}` in my prompt would be read as session state; passing the instruction
  as a callable avoids that.
- **Privacy:** LiteLLM fetches a model price list from GitHub on import; set `LITELLM_LOCAL_MODEL_COST_MAP=True`
  so only SubAPI calls leave the machine.

**Golden set (one run each, Sonnet via SubAPI, 2 workers):**

| Engine | Pass | Avg latency / case | Avg tokens / case |
|---|---|---|---|
| Pydantic AI | 12/12 | 16.9 s | 17.0k |
| Raw loop | 12/12 | 16.4 s | 15.7k |
| Google ADK | 12/12 | 15.6 s | 18.4k |

Speed is tied (runs vary ±6 s). ADK uses ~8% more tokens than Pydantic AI (it adds its own system text, and the
paused `apply_change` adds one tool round-trip per gated change).

**Verdict (for now):** keep Pydantic AI as the default — fewest workarounds against SubAPI. ADK is the stronger
fit *if* Week 2's client-confirmation flow must pause for days: its resumable sessions + tool confirmation do
exactly that, where Pydantic AI would need my own persistence. Next: try ADK's persistent session service for a
pause that survives a restart, then decide.

## 2026-12-11 — Week 2 harness: what can go wrong in a run, and what the code does about it
Failure modes I have actually seen or that the design depends on, and the harness answer for each:

| Failure | Seen? | Harness answer |
|---|---|---|
| SubAPI `504 CLI request timed out` under load | yes, Week 1 evals (no retries → case lost) | `Retrier`: 3 tries, backoff 2 s → 4 s (max 20 s), only for 408/409/429/5xx/timeouts/connection errors; 400s fail fast so a bad request is never hammered. Every retry is a `retry` line in the trace; the summary counts `retries`. |
| Model calls the same tool with the same args again and again | not yet: 0 of 98 traces repeat a read tool with identical args (Sonnet); cheap insurance for weaker models and long notes | Loop guard in `Toolbox.dispatch`: the 3rd identical call is answered with "repeated call… use the earlier result or list it under Unresolved" instead of running. Shared by all engines because it lives in the Toolbox. |
| Run never ends | design | Step cap (`CRA_MAX_STEPS`, existed) |
| Run gets expensive | design | Token budget `CRA_MAX_TOKENS` (default 150k ≈ 8× an average case): raw loop and ADK check the trace totals after each model call; Pydantic AI uses `UsageLimits(total_tokens_limit=…)`. Outcome `budget`. |
| Two runs at the same moment overwrite each other's trace | **found today**: 3 engines started together wrote into one file (same-microsecond timestamp) | Trace name now has pid + random part; regression test `test_tracers_created_at_the_same_moment_get_separate_files`. |
| Approval implied, not stated ("Priya seemed happy") | Week 1 grader + my note that R09 passed even with the guard off | New eval R10; the code guard needs a name **and** an approval word on the same line. |

**Why a shared `agent/harness.py` and not each framework's own retry option:** three engines, one behaviour
and one trace format. Pydantic AI and LiteLLM both have retry settings, but they retry silently (nothing in my
trace) and differ per engine. Cost: a subclass per engine (`RetryingModel`, `SubApiClient`).

**`CRA_SIMULATE_504`:** injects N fake 504s before the first real call. It makes the retry path visible in a
live demo and in the trace without waiting for SubAPI to actually time out. Off by default.

**Live check (Sonnet via SubAPI, `CRA_SIMULATE_504=1`, call-2026-12-03):** raw, Pydantic AI and ADK each logged
1 retry after 1 s, then finished with outcome `done` and the same two decisions (D-0007 confirmed by Priya,
D-0008 pending).

**Not done this week (moved, not dropped):** the post-call recap where a client reply flips `pending` →
`confirmed` needs a pause that survives a restart. ADK's resumable sessions can do it (see the spike above);
Pydantic AI would need my own persistence. And the "what if we change this?" dry run. Both are the first items
for Week 3 alongside the larger eval set.

**Process note:** today's harness changes were written test-first. The exceptions were the two budget tests
for Pydantic AI and ADK, which I added after wiring the budget and did not watch fail first.

**Golden set after the harness (Pydantic AI, Sonnet via SubAPI, 2 workers, 13 cases incl. new R10):**
13/13 pass, avg 19.4 s and 21.4k tokens per case (Week 1: 16.9 s, 17.0k on 12 cases). R10 alone uses 35.8k,
which explains part of the rise; one run only, so I can't separate the rest from gateway variance. No retries
fired in this run.
