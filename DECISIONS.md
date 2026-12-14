# Decisions

Decision log for VerdictIQ. Newest entries last. Each entry has Context, Decision, Alternatives and Consequences.

---

## 2026-12-04 — Problem choice: decide on claims, not extract them

**Context.** We needed a Week 1 problem that is real, has public evidence, and needs more than one LLM call. Public cases show the same pattern in several industries. Contract value leaks after signature (WorldCC/Ironclad: ~11%; WorldCC/Deloitte 2023: 8.6%). Kraft Heinz recovers ~$124M/yr of invalid deductions with retailer-specific agents (HighRadius). Asurion kept its OCR tool and added an agent only on the invoice exception queue, and touchless went from <20% to >70% (Microsoft story). A food manufacturer was overbilled ~$20,250 across 36 of 488 freight invoices (Portcast). All of these sources are vendor-published.

**Decision.** Build a decision layer that checks claims (invoices, credit notes) against agreements (contracts, amendments) and returns an explained verdict. Start with one vertical: freight invoices vs a rate card.

**Alternatives.** A general contract Q&A assistant (no clear "done", hard to evaluate). An extraction tool (crowded and commoditised). A multi-vertical product from day one (too broad for a week).

**Consequences.** Clear success test: one verdict per invoice, with evidence. Freight gives simple arithmetic and clear test cases. Other verticals become new rule packs, not new engines.

---

## 2026-12-04 — Extraction out of scope; facts adapter is the plug point

**Context.** Extraction is commoditised and every client already has a tool. Building our own would eat the week and add noise to evals.

**Decision.** VerdictIQ reads pre-extracted facts as JSON. `adapters/facts_json.py` turns them into Pydantic models. Each fact carries a `Source` (doc, page, field, raw text). Any extractor can plug in by writing an adapter to this shape.

**Alternatives.** Run OCR or an LLM on PDFs inside VerdictIQ. Rejected for Week 1.

**Consequences.** Evals measure decisions only. Citations come from the extractor's source info. We trust the input facts; bad extraction gives bad verdicts. This is a stated limitation.

---

## 2026-12-04 — Framework: LangGraph + Pydantic

**Context.** The flow has fixed stages (load, connect, check, verdict, report) and one agentic step (investigate). Week 2 adds a human approval pause before any dispute email. Week 3 adds trajectory evals.

**Decision.** Use LangGraph `StateGraph` for orchestration and Pydantic v2 for all data and LLM output validation. Call the LLM with the plain `openai` SDK inside nodes, not LangChain wrappers.

Why:
- An explicit graph matches fixed stages plus one bounded loop.
- Interrupts give us the Week 2 approval gate.
- Explicit nodes make trajectory evals easy: the trace is the list of nodes and actions.

**Alternatives.**
- **PydanticAI.** Good typed outputs. Kept as the backup choice.
- **OpenAI Agents SDK.** Implicit loop, Responses-API-first, and relies on native tool calling. SubAPI only emulates tool calling and does not support the Responses API.
- **CrewAI.** Built for multi-agent roles. We do not need roles.

**Link to raw-loop lessons.** See "2026-12-04 — Raw-loop lessons". The raw loop showed what we would hand-build: state carried by hand, hand-made tracing, and nested `if`s for branching. That is why we chose an explicit graph (named steps, conditional edges, one trace wrapper) and an interrupt for the Week 2 pause.

**Consequences.** Honest note: SubAPI gives us no native tools, so LangGraph's value here is the explicit graph, branching and interrupts, not "agent magic". The agent loop itself is our own code inside the `investigate` node.

---

## 2026-12-04 — LLM via SubAPI

**Context.** The team has a Claude subscription. SubAPI is a local OpenAI-compatible gateway that runs the Claude Code CLI. It supports Chat Completions only (Responses API returns 501). It rejects `temperature`, `top_p`, `max_tokens`, `stop`, `seed` and any unknown field with a 400. Tool calling is emulated and experimental, `strict` is rejected, and tools cannot be combined with `response_format`. It is stateless and adds ~0.8k tokens per call.

**Decision.**
- Use `response_format: json_object` and validate every reply with Pydantic. Code controls the flow; the LLM only fills JSON.
- Send no sampling parameters.
- Client `timeout=150`, `max_retries=0`. Our own retry on 429, honouring `Retry-After`, max 2 retries. Fail gracefully with a clear message if the endpoint is down. *(Retry part superseded by "LLM retry and timeout policy (Week 2)", 2026-12-11.)*
- Record `usage` on every call. Report an API-equivalent cost estimate ($3 / $15 per million input / output tokens). Marginal cost is $0.
- Model `claude` (Sonnet, low effort) by default; `claude/haiku` for cheap calls.
- Add a deterministic mock LLM (`--llm mock`) so tests and smoke runs need no SubAPI.

**Alternatives.** Direct Anthropic or OpenAI API keys (cost, key handling in a public repo). Native tool calling through SubAPI (emulated, cannot combine with JSON mode).

**Consequences.** No sampling control, so outputs vary run to run. Mock results prove the pipeline; only SubAPI runs prove the agent's choices. SubAPI is built for macOS/Linux; Windows needs verification.

---

## 2026-12-04 — Deterministic rule engine; the LLM never decides pass/fail

**Context.** LLMs are unreliable at exact arithmetic and their reasoning is hard to audit. Finance users need to see exactly why a verdict was reached.

**Decision.** Rules are deterministic Python templates (`compare`, `tolerance`, `must_exist`, `cross_doc_match`, `calculation`, `date_window`, `lookup` stub, `uniqueness`) configured by a YAML rule pack. In `investigate`, the LLM picks one action from a fixed menu. Code runs the action and decides whether the evidence explains the failure. `verdict` is plain code. In `report`, every number the LLM writes is checked against the evidence; if one is not there, we use a template explanation.

**Alternatives.** Let the LLM judge each rule. Let the LLM write the final verdict.

**Consequences.** Verdicts are reproducible for the same evidence. The LLM's job is narrow: choose where to look, and write a short explanation. This narrowness is also what makes it testable.

---

## 2026-12-04 — R1 checks the base contract rate on purpose

**Context.** Case 13 has a stale amendment (A1) and a newer one (A2). If R1 used "the current effective rate", the rule engine would silently pick a rate, and the invoice would just PASS. The user would never see that an amendment was involved, or which one.

**Decision.** R1 compares the invoice rate to the **base** contract rate. Amendments are found by investigation. `find_amendment` applies precedence from `precedence.yaml`: only amendments effective on or before the invoice date; latest effective date wins; same date with different rates is a conflict -> `NEEDS_REVIEW`.

**Alternatives.** Resolve the effective rate in `connect` before rules run. Simpler, but hides the reasoning.

**Consequences.** Amendment cases come out as `PASS_EXPLAINED` with the amendment cited, not as a silent `PASS`. Investigation has real work to do, which makes the "disable investigate" eval meaningful. Cost: an extra LLM step on every amended invoice.

---

## 2026-12-04 — Invoice-number uniqueness uses a per-case ledger.json

**Context.** R4 (invoice number unique per vendor) needs history. Each case is a self-contained folder. There is no database.

**Decision.** Each case folder may include a `ledger.json` listing previously seen invoice numbers per vendor. The `uniqueness` template checks against it.

**Alternatives.** A shared ledger across all cases (makes case order matter and tests flaky). A SQLite store (more setup than Week 1 needs).

**Consequences.** Cases stay independent and repeatable. In production the ledger would come from the AP system; the template stays the same.

---

## 2026-12-04 — Raw-loop lessons

**Context.** Before using LangGraph we wrote the same flow as a plain Python loop (`verdictiq raw-loop`) to see what the framework actually buys us.

**Decision.** Keep the raw loop (`src/verdictiq/raw_loop.py`, 2 tools: `get_invoice_line`, `get_contract_rate`, max 5 steps) in the repo as a comparison.

**Lessons.**
- **State:** we had to carry `history` by hand and re-send it every call (SubAPI is stateless), so prompt size grows each step.
- **Schema validation:** wrong argument names from the model surface as Python `TypeError`s we catch by hand; with the graph, one Pydantic decision model plus one repair re-ask covers every node.
- **Tracing:** every tool call needed an explicit `tracer.emit`; in the graph a single node wrapper traces every step with latency.
- **Branching:** the raw loop answers one question for one line (88 lines). Adding "no contract → skip", "nothing failed → skip investigate" and per-failure loops would mean nested `if`s; the graph expresses them as two conditional edges.
- **Honest note:** the graph version is not shorter (graph.py + investigate.py ≈ 450 lines). The rules, actions and precedence are plain Python either way. LangGraph buys named, traceable steps and a place for the Week 2 interrupt, not less code.

**Consequences.** We have a fair baseline for the Week 1 reflection.

**Link to framework decision.** See "2026-12-04 — Framework: LangGraph + Pydantic". Hand-carried `history` -> explicit graph state. Per-call `tracer.emit` -> one node wrapper for tracing. Nested `if`s -> two conditional edges. The raw loop has no place to pause, which is why the Week 2 approval gate relies on LangGraph interrupts.

---

## 2026-12-04 — Week 1 scope cut

**Context.** One week. The goal is a working, traceable pipeline with a small honest eval.

**Decision.** In Week 1: one pack (freight rate card), 15 synthetic cases, the full graph, mock mode, JSONL traces with Rich live view, `eval` with basic metrics.

Moved to **Week 2**: approval interrupt before any dispute email, dispute drafts, step and cost caps per run, retry/timeout hardening, loop detection tests, prompt-injection case, context trimming.

Moved to **Week 3**: 50+ cases, dev/held-out split, LLM-as-judge for explanations with hand-label agreement, trajectory checks, weakened-agent check.

Moved to **later**: compiling rules from `rules.md`, reviewer decisions -> proposed rules, more packs.

**Alternatives.** Start the approval gate in Week 1. Rejected: nothing is sent yet, so there is nothing to approve.

**Consequences.** Week 1 numbers come from a small, synthetic set. We say so in the README.

---

## 2026-12-04 — Reflection: what LangGraph made easy, what got in the way

**Made easy**
- Explicit nodes. Each stage is a small function with a clear input and output.
- Conditional edges. "No contract -> verdict" and "no failures -> skip investigate" are one line each.
- Typed state. A Pydantic/TypedDict state makes it clear what each node reads and writes.
- Trace hooks per node. Wrapping each node gave us a clean trace without touching the logic.

**Got in the way**
- State merging for lists. Without a reducer, list fields are replaced, not appended. We avoided the issue by keeping trace events in a `Tracer` object outside the state; Week 2 checkpointing (for the approval interrupt) will force us to make state fully serialisable.
- Non-serialisable objects (LLM client, tracer, pack) do not belong in state. We passed them through closures in `build_graph`.
- The prebuilt agent pieces (ToolNode, `create_react_agent`) assume native tool calling, which SubAPI only emulates. So the agent loop lives *inside* one node (`investigate`) with our own JSON action menu; LangGraph orchestrates the stages around it.

**Numbers**

Golden set: 15 synthetic freight cases. Run on 2026-12-04, Windows 11, SubAPI -> Claude Code CLI, model `claude` (Sonnet, low effort).

| Metric | Real model (SubAPI) | Mock |
|---|---|---|
| Verdict accuracy | 15/15 (100%) | 15/15 (100%) |
| Failed-rules accuracy | 100% | 100% |
| Overcharge accuracy (±$1) | 100% | 100% |
| False-alarm rate (innocent flagged MISMATCH) | 0% | 0% |
| Missed-mismatch rate | 0% | 0% |
| Errors | 0 | 0 |
| Avg latency / case | 15.5 s | 14 ms |
| p95 latency / case | 33.6 s | 17 ms |
| Avg tokens / case | 3,625 | 0 |
| LLM calls (15 cases) | 34 | 30 |
| Est. cost, API-equivalent | $0.21 total (~$0.014/case) | $0 |
| Explanations from LLM (passed number check) | 15/15 | template |

Where the time goes: about 6 s per SubAPI call (CLI start-up and ~0.8k token overhead per call). Clean cases need 1 call (report only). Rate mismatches need 5 (4 investigate + report).

Observations from the real traces:
- Cases 12/13 (amendment): the model picked `find_amendment` first and concluded right after -> 3 calls.
- Case 15 (conflict): after `find_amendment` returned a conflict, the model still tried `find_credit_note` and `apply_tolerance` -> 2 wasted calls. Week 2: stop in code on a conflict.
- Raw loop (`raw-loop --case case_04`): MISMATCH in 3 calls, 4,482 tokens, 18.8 s.

Caveat: 15 synthetic cases written by the same team that wrote the rules. 100% here shows the pipeline is correct end to end, not that it generalises. Week 3 adds 50+ cases, a held-out split and a weakened-agent check.

Reports: `evals/reports/sample_subapi_2026-12-04.md`, `evals/reports/sample_mock_2026-12-04.md`. Sample trace: `runs/sample/case_04_subapi.jsonl`.

---

## 2026-12-04 — Independent QA round and fixes

**Context.** 15/15 on our own generated cases proved the pipeline runs, not that verdicts are right. Four independent QA passes (fresh-user install, 25 hand-written customer cases with expectations fixed before running, raw extractor integration, robustness/safety with a fake LLM server) tested the build without seeing our reasoning.

**What they found (before fixes).** 20/25 on hand-written cases. Two silent wrong PASSes: an amendment that *lowers* the rate while the vendor bills the old rate (our "R1 checks the base rate" call missed it), and EUR invoice vs USD contract. Also: lane spellings (`→`, `40' HC`) gave CANNOT_CHECK, an explained line could hide an unchecked line, Windows Git Bash crashed on Unicode output, no LLM-call cap per invoice, timeouts reported as "endpoint down", empty/negative invoices passed, an explanation could contradict the verdict. The LLM never caused a wrong verdict.

**Decision.**
- R8: billed rate <= rate *in force* (shared precedence helper, also used by the investigation). R1 stays on the base rate so raises still show as PASS_EXPLAINED with evidence.
- R9 currency must match (needs review), R10 data quality (empty, NaN, negative rate, duplicate line ids).
- Verdict policy: unexplained fail -> MISMATCH; else any needs-review/conflict/LLM error -> NEEDS_REVIEW (with potential overcharge); else any unchecked line -> CANNOT_CHECK; else explained -> PASS_EXPLAINED; else PASS.
- Investigation stops in code once a failure is explained or a conflict is found (the real model wasted 2 calls on case_15 before). One investigation per invoice line. Per-invoice LLM budget (`VERDICTIQ_MAX_LLM_CALLS`, default 12); exceeding it -> NEEDS_REVIEW, never a guess.
- The explanation is rejected if it contradicts the verdict; vendor free text is no longer sent to the model.
- UTF-8 console on Windows, friendly CLI errors, timeout != unreachable.
- The 25 QA cases are now a second eval suite (`data/cases/freight_qa`, `eval --suite qa`).

**Not fixed (Week 2).** Extractor integration: today a customer writes a mapper to our JSON (example in `examples/extractors/`). An OCR misread still becomes a confident MISMATCH because extractor confidence cannot reach the engine. Planned: a per-field contract (value/raw/confidence/page/bbox) and "low-confidence failing field -> NEEDS_REVIEW (possible extraction error)".

**Consequences.** The headline number is now "40 cases, 25 of them written independently", which is a much more honest claim than 15/15 on our own data.

**Re-verification (same day).** A second independent QA pass on a fresh clone confirmed all 10 fixes and found two new issues, both fixed:
- When the LLM budget ran out, the reported overcharge silently left out the lines that were never investigated. Now, if the model fails for any reason (timeout, bad JSON, budget), the remaining deterministic actions run in a fixed order (amendment, credit note, tolerance), so every line is still checked and counted. Code still decides.
- The contradiction check was a keyword list, so "Everything checks out" slipped through. It is now structural: a MISMATCH explanation must use mismatch vocabulary and state the exact overcharge, and must not use approval phrases (negated phrases such as "should not be approved" are allowed). If any of this fails, the template explanation is used.

---

## 2026-12-11 — The payment hold replaces the dispute email

**Context.** The Week 1 plan said Week 2 would add a dispute email behind an approval gate. On 2026-12-11 the user chose a different action.

**Decision.** On an overcharge MISMATCH the action is a payment hold record. Code fills every field from the evidence. There is no LLM-written text and no contact data. Other verdicts get a code-written recommendation only.

**Alternatives.** A dispute email (needs vendor contacts, LLM-written text, and an injection path into a sent message).

**Consequences.** Simpler and safer. The action cannot carry injected text. Nothing leaves the machine. Releasing or deleting holds is out of scope this week.

---

## 2026-12-11 — No auto-approve

**Context.** Evals and batch runs would be easier if a flag could approve holds.

**Decision.** There is no `--auto-approve` flag and no code path that writes `held` without a human `approve`. `eval` runs with `--no-action` by default. `eval --with-actions` checks that a proposal exists when expected, and never approves. `--by` defaults to `local-user`, so the OS username is never recorded.

**Alternatives.** A test-only flag. Rejected: a flag that skips approval is the failure we guard against.

**Consequences.** Tests resume through the Python API. A second hold for the same vendor and invoice number is refused.

---

## 2026-12-11 — Tool args must target the current line

**Context.** Week 1 tools took no inputs. Week 2 gives them declared schemas, so the model can now pass a `line_id`.

**Decision.** A tool called with a `line_id` other than the line under investigation returns `invalid_args` with the hint "you are investigating line L1". `find_credit_note` keeps its Week 1 filter and never widens to other lines.

**Alternatives.** Allow any line on the invoice. Rejected: evidence for one line could explain away another.

**Consequences.** A tool can never use another line's evidence. Tests cover the similar-line-ids case (h06).

---

## 2026-12-11 — The fallback completes unrun tools

**Context.** A model can conclude early, hit the step cap on errors, have a tool disabled, loop, or run out of budget. Each could leave a line "unexplained" and cause a false MISMATCH.

**Decision.** In every one of those cases, the deterministic fallback runs each tool not yet run successfully before code decides. A tool failure in the fallback gives `error`, which maps to NEEDS_REVIEW. The fallback costs no LLM calls and is exempt from step caps. Each step is traced as `fallback`.

**Alternatives.** Trust the model's early conclusion. Rejected: it would break the 0% false-alarm gate.

**Consequences.** The verdict is the same as the deterministic one on every degraded path.

---

## 2026-12-11 — Cost cap: $0.10 per run

**Context.** The Week 1 average is about $0.015 per case. The worst case uses 12 LLM calls.

**Decision.** `VERDICTIQ_MAX_COST_USD` defaults to $0.10, about 6 times the average. The check runs before each call: spend so far plus an estimate (average of earlier calls, or $0.01 for the first).

**Alternatives.** A tight cap near the average (would stop normal runs). No cap (Week 1).

**Consequences.** On a stop, no more LLM calls are made, the fallback finishes, and the template explanation is used. The hold is still proposed.

---

## 2026-12-11 — SQLite checkpointer

**Context.** Approval can happen in a later terminal session, so the paused run must be saved.

**Decision.** Compile the graph with `SqliteSaver` (`langgraph-checkpoint-sqlite`) at `runs/checkpoints.sqlite`, with `thread_id = run_id`. The node calls `interrupt(proposal)`. `approve` and `reject` resume it. The file is gitignored.

**Alternatives.** An inline `y/N` prompt (blocks evals, saves nothing). A pending-files queue (the approval sits outside the agent and the trace).

**Consequences.** One new dependency. A resumed run appends to the same trace file, with one `run_end` that sums both sessions.

---

## 2026-12-11 — Amendment note exposed on purpose, fenced as untrusted

**Context.** The bootcamp asks for an injection test through a tool result. In Week 1 the amendment `note` reached no prompt, so there was nothing to test.

**Decision.** `find_amendment` now returns the note. The note and the credit-note reason are wrapped as `{"untrusted_text": ...}` only when put in a prompt. Evidence keeps the raw text so grounding checks still work. A detector traces `injection_suspected` and adds a report warning. It never changes the verdict.

**Alternatives.** Keep the note out of prompts (no real test). Strip suspicious text (hides the signal).

**Consequences.** Cases h01 to h03 inject through real tool results. The verdict matches the clean twin, and the hold proposal carries no injected text.

---

## 2026-12-11 — Credit-note reason kept out of evidence text

**Context.** Review found the raw credit-note reason in `Evidence.text`. Evidence is shown to people as an audit quote. We first ruled to keep it (R2), then reversed after review.

**Decision.** The reason is removed from the evidence text. It stays in the untrusted field only. `HoldProposal` does not copy evidence text.

**Alternatives.** Keep it as an audit quote. Rejected: injected text would reach the CLI and the proposal.

**Consequences.** Tests check that prompts and proposals never carry the reason.

---

## 2026-12-11 — Parallel worktree execution

**Context.** The user needed everything done before 15:00.

**Decision.** Switch from one task at a time to parallel waves in git worktrees, with one combined review per wave. Wave A: retry, recommend, hold models, harness case data. Wave B: tools and budget, prompt and injection, graph actions and CLI.

**Alternatives.** One review per task (slower).

**Consequences.** More findings land per review. Worktrees were created from `main`, so each agent first ran `git reset --hard week-2`.

---

## 2026-12-11 — h10 is keyed PASS

**Context.** Case h10 bills a rate 0.6% over the contract rate. The brief expected PASS_EXPLAINED.

**Decision.** Key h10 as `PASS`. The R1 tolerance already passes it, the same as QA case q05. `rules.md` is the source for keys, and the brief's table was wrong.

**Alternatives.** Change the rule. Rejected.

**Consequences.** None for accuracy. The key follows the rules, not the brief.

---

## 2026-12-11 — Monday's findings

**Context.** Task 1 re-ran the Week 1 baseline and built the failure categoriser (`evals/categorize.py`).

**Findings.**
- The real-model Week 1 baseline is 40/40 with no failures (`sample_subapi_40cases_2026-12-04.md`).
- The mock eval showed one `hallucinated` count, from q11 (EUR invoice vs USD contract, NEEDS_REVIEW). This is not a real hallucination. The Week 1 explanation guard rejects even the code's own template for NEEDS_REVIEW and says it "contradicted the verdict".

**Decision.** Do not change the guard this week. It fails safe: the output is the template anyway.

**Consequences.** Known Week 3 fix: stop the guard rejecting the code's own template, or fix the NEEDS_REVIEW wording. Until then, one mock `hallucinated` count on q11 is expected.

---

## 2026-12-11 — Trace event names: spec names map to kind/name pairs

**Context.** Spec §6.7 names the harness events (`approval_requested`, `action_written`, ...). The trace schema already has a `kind` field plus a `name` field, and the code emits the events as kind/name pairs.

**Decision.** Keep the kind/name pairs. The mapping is:

| Spec event | kind / name |
|---|---|
| `injection_suspected` | `guard` / `injection_suspected` |
| `approval_requested` | `approval` / `requested` |
| `approval_granted` | `approval` / `granted` |
| `approval_rejected` | `approval` / `rejected` |
| `action_written` | `action` / `written` |
| `action_skipped` | `action` / `skipped` (meta `reason`: `no_action` or `not_overcharge`) |

`approval`/`requested` is emitted when the hold is proposed, before the pause. `action`/`skipped` is emitted when a MISMATCH run ends without a proposal.

**Alternatives.** Rename the events to the spec's flat names. Rejected: it would add new `kind` values for one event each.

**Consequences.** To find a spec event in a trace, filter on kind and name. The q11 template-guard item from "Monday's findings" is now fixed (the NEEDS_REVIEW guard accepts "NEEDS_REVIEW"), so the mock eval no longer counts a `hallucinated` on q11.

---

## 2026-12-11 — Cost and latency rose versus Week 1

**Context.** Week 1 real-model baseline: avg 17.5 s per case, about $0.015, about 3.9k tokens per case. The Week 2 51-case real run: avg 22.1 s, $0.0221, about 6.1k tokens per invoice (137 LLM calls).

**Causes.**
- The system prompt now carries the declared tool schemas.
- The fallback completion runs every unrun tool before a MISMATCH, trading cost for zero silent misses.

**Decision.** Accept the trade-off. The extra cost buys 0% missed mismatches.

**Consequences.** Next step: trim the tool-menu prompt.

---

## 2026-12-11 — LLM retry and timeout policy (Week 2)

**Context.** Week 1 retried only on 429, at most 2 retries ("LLM via SubAPI", 2026-12-04). A slow or flaky gateway (timeout, 5xx, dropped connection) failed the call at once.

**Decision.** `_chat_with_retry` in `llm.py` wraps every LLM call.
- Per-call timeout `VERDICTIQ_LLM_TIMEOUT_S` (150 s). The SDK's own retries stay off (`max_retries=0`).
- Up to 3 attempts in total (`VERDICTIQ_LLM_MAX_RETRIES`) on a read timeout, HTTP 5xx, a connection dropped mid-request and 429.
- Backoff 1 / 2 / 4 s, capped at 8 s, with ±20% jitter. On 429, `Retry-After` is used instead, clamped to 0..60 s.
- No retry on other 4xx or on a refused connection (connect error or connect timeout). A refused connection means SubAPI is not running: fail fast with a clear message.
- Retries respect the run's wall-time cap: the wait is checked against the RunBudget before sleeping and again after. A retry that would pass the cap is not made, and `budget_stop` is traced.
- Each retry is traced as a `retry` event with the reason, attempt and backoff.

**Alternatives.** The SDK's built-in retries (no trace events, no budget check). Retrying 4xx (a bad request stays bad).

**Consequences.** Injected `llm=timeout` and `llm=http500` faults are retried and give the same verdict. Supersedes the retry part of "LLM via SubAPI" (2026-12-04).

---

## 2026-12-11 — Context policy for the investigate prompt

**Context.** Each investigate step sends the whole state to the model. Without a policy, the prompt grows with every step, and document text (amendment notes, credit-note reasons) could reach the model as instructions.

**Decision.** `agent/prompt.py` builds the prompt by code.
- The last 3 steps are kept in full. Older steps become one-line summaries (`tool → outcome`).
- Each observation and the echoed args are capped at 300 chars.
- Document text is fenced as `{"untrusted_text": ...}`. The invoice part carries no free text.
- The prompt is capped at 6000 chars. If it is too long, the oldest full steps are summarised first; only then is it truncated.
- Every `llm_call` event traces `prompt_chars`.

**Alternatives.** Send the full history (grows without limit). Ask the LLM to summarise (costs a call, and the summary is not trusted).

**Consequences.** Prompt size is bounded and visible in the trace. Older steps lose detail, so the model sees only their outcome.

---

## 2026-12-11 — Framework spike: PydanticAI vs LangGraph

**Context.** Week 1 compared the frameworks only on paper. This week we built a real spike: the investigate step only, rebuilt with PydanticAI 2.80. It has typed tools that wrap `agent/tools.py`, an `AgentNote` output with no verdict field, and the same rule that code decides the verdict. We ran it on the real model, 2 runs each, on case_04, case_12 and q08.

**Evidence.** All 3 cases got the correct verdict and overcharge in both versions. On the two unexplained lines, PydanticAI used 2 LLM calls and took 12-14 s. The LangGraph investigate node used 4 calls and took 35-37 s, because the model asked for all three tools at once (parallel tool calls). case_12 was a tie: 1 call each. The spike had nothing to match our SQLite checkpoint and `interrupt` for the payment hold, run-level `RunBudget`, traced retry harness or `Faults`. The PydanticAI approval and durable-exec features are not verified.

**Decision.** Keep LangGraph as the orchestrator. Do not add pydantic-ai as a runtime dependency; it is only the optional `spike` extra.

**Consequences.** Next step: allow several tool calls per model turn inside our `investigate` node, then re-run the 51-case eval. Full results: [spikes/pydanticai_investigate/RESULTS.md](spikes/pydanticai_investigate/RESULTS.md).

---

## 2026-12-18 — Weakened-agent modes: proving the evals can fail (Week 3)

**Context.** An eval suite that scores a broken agent the same as the real one measures nothing. We need a switch that makes the agent deliberately worse, then a check that the scores drop.

**Decision.** `harness/weaken.py` defines three eval-only modes, passed as `run_case(..., weaken=...)`, `run_evals(..., weaken=...)` and `verdictiq eval --weaken <mode>`.
- `no_investigate`: the investigate node returns no investigations. The tools, the model AND the code fallback are all skipped. The fallback must be skipped too: it re-runs every unrun tool, so leaving it on would hide the weakening.
- `no_amendment_tool`: `find_amendment` is removed from the tool menu (system prompt and `remaining_tools`), refused as `unknown_tool` if the model still asks for it, and left out of the fallback.
- `small_model`: every LLM call uses `VERDICTIQ_WEAK_MODEL` (default `claude/haiku`, the SubAPI cheap model id) through `llm.model_override`. It is reset after each run, so a reused client is never left weakened.
- `verdictiq run` has no `--weaken` option, so a normal run can never be weakened. A typo is a ValueError / exit 2, never ignored.
- Each weakened run traces `run_start` with `weaken` in its meta, then a `weaken` event. The eval report has a `weaken` field, a "WEAKENED AGENT" banner, and `-weaken-<mode>` in the filename.
- The verdict stays code-decided. Every mode removes evidence, so it can only turn a PASS_EXPLAINED into a MISMATCH (a false alarm), never a MISMATCH into a PASS.

**Evidence (mock LLM, suite all, 51 cases, 2026-12-18).** Samples are in `evals/reports/sample_mock_*_2026-12-18.md`.

| run | verdict accuracy | false-alarm rate | missed-mismatch rate | overcharge accuracy |
|---|---|---|---|---|
| baseline | 100.0% | 0.0% | 0.0% | 100.0% |
| `--weaken no_investigate` | 84.3% | 29.4% | 0.0% | 78.4% |
| `--weaken no_amendment_tool` | 88.2% | 17.6% | 0.0% | 88.2% |
| `--weaken small_model` | 100.0% | 0.0% | 0.0% | 100.0% |

**Consequences.**
- `no_investigate` breaks 8 cases: all 5 PASS_EXPLAINED become MISMATCH, the 2 conflict cases (NEEDS_REVIEW) become MISMATCH, and q25 (CANNOT_CHECK) becomes MISMATCH. `no_amendment_tool` breaks the 6 that depend on an amendment. The credit-note cases (case_14, h02) still pass, as they should.
- `small_model` scores the same as the baseline on mock. This is expected: the mock ignores the model id, so the mode is recorded but cannot change anything offline. Measuring the effect of a smaller model needs a real-model run (SubAPI was down on 2026-12-18).
- No mode raises the missed-mismatch rate. The suite detects these weakenings through false alarms only. Weakening the rules themselves is a different test.

---

## 2026-12-18 — LLM judge rubric v1 → v2 (Week 3)

**Context.** The first real judge run (rubric v1, 51 baseline explanations, `evals/reports/judge_v1_20261218-103650-*.json`) failed `faithful` on 47 of 51. The reasons were all of one kind: "the claim that 13 checks were run is not in the case facts", "the 1% tolerance does not appear in the case facts". The judge gets the documents (`facts_summary`), but those facts come from the rule engine. The amounts, rates and lines in the same explanations were correct.

**Decision.** Rubric v2 adds one paragraph to `faithful`: statements about the automated checks themselves (number of checks, rule ids, the tolerance, "no warnings") are accepted unless they contradict the case facts. Faithfulness is judged on amounts, rates, quantities, dates, lines and documents. Nothing else changes. v1 stays in `evals/judge.py` (`RUBRICS`), and `run_judge --rubric v1|v2` picks one, so both can be scored against the same human labels.

**Evidence (same 51 explanations, real judge).**

| criterion | v1 | v2 |
|---|---|---|
| faithful | 7.8% | 92.2% |
| right_reason | 74.5% | 76.5% |
| actionable | 27.5% | 31.4% |
| clear | 86.3% | 88.2% |
| all four | 3.9% | 21.6% |

**Consequences.** `actionable` stays low under both rubrics: the explanation does not say what to do next (the next step lives only in the separate recommendation). That is a real agent weakness, not a judge artefact, and it is Fix 2 in EVALS.md. Agreement with the human labels decides which rubric is used for the final numbers.

---

## 2026-12-18 — Failure categories linked to fixes, with before/after counts (Week 2 feedback, Week 3 fixes)

**Context.** Week 2 feedback: pair each top failure category with the code fix and a before/after count. Week 3 adds three fixes, each measured on the full real-model dev set (51 cases) before and after.

| Category | Fix (commit) | Before | After | Source |
|---|---|---|---|---|
| `hallucinated`, "no potential overcharge pending review" on PASS | Guard allows that phrase on a PASS (Week 2, `tests/test_real_model_failures.py`) | 11 of 40 (Week 1 real run) | 0 of that phrase in 5 later real runs | EVALS "Golden cases from real-model failures"; baseline/final reports 2026-12-18 |
| `hallucinated`, "The overcharge is 0.0" on PASS | Fix 1, `a6ff755`: guard allows a stated zero overcharge on a PASS | 3 and 4 (baseline runs 1, 2) | 1 (Fix 1 run), 0 / 0 / 0 (final runs) | `sample_subapi_baseline_run*`, `sample_subapi_fix1`, `sample_subapi_final_run*` |
| completeness: failed rule not named / document not cited | Fix 2, `7d9da86`: explanation names rule id and line, cites the document number, ends with the code's next step | 3 failed checks per run (case_10, q22, case_14) | 0 in all 3 final runs | same |
| explanation not actionable (judge) | Fix 2 | 31.4% actionable | 98.0% | `sample_judge_v2_baseline_run1`, `sample_judge_v2_final_run3` |
| correctness: overcharge depends on tool order | Fix 3, `5870da8`: credit kept separately from the amendment gap | h07 480.00 vs 280.00 in 1 of 3 final runs | 280.00; unit test pins both orders | `sample_subapi_final_run3`, `sample_subapi_fix3` |
| `gave_up_early` (model stops before checking both documents) | Week 2 code fallback completes every unrun tool | 0 in real runs (model always finished) | 0; `model_completed_checks` 100% in final runs | final runs; shows up only under `--weaken` or faults |
| `infra` / `budget_stop` | Week 2 retries + wall-time cap | 2 / 1 (baseline run 1, gateway under parallel load) | 0 / 0 (final runs, no parallel load) | baseline / final reports |

**Consequences.** Fix 1 is a phrase allowance and the model found one more wording after it (q01 in the Fix 3 run: "no overcharge (0.0) or potential overcharge pending review"). The next guard change should be structural, not another phrase. See EVALS "Improvements".
