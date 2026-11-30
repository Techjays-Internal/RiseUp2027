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

**Consequences.** Honest note: SubAPI gives us no native tools, so LangGraph's value here is the explicit graph, branching and interrupts, not "agent magic". The agent loop itself is our own code inside the `investigate` node.

---

## 2026-12-04 — LLM via SubAPI

**Context.** The team has a Claude subscription. SubAPI is a local OpenAI-compatible gateway that runs the Claude Code CLI. It supports Chat Completions only (Responses API returns 501). It rejects `temperature`, `top_p`, `max_tokens`, `stop`, `seed` and any unknown field with a 400. Tool calling is emulated and experimental, `strict` is rejected, and tools cannot be combined with `response_format`. It is stateless and adds ~0.8k tokens per call.

**Decision.**
- Use `response_format: json_object` and validate every reply with Pydantic. Code controls the flow; the LLM only fills JSON.
- Send no sampling parameters.
- Client `timeout=150`, `max_retries=0`. Our own retry on 429, honouring `Retry-After`, max 2 retries. Fail gracefully with a clear message if the endpoint is down.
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
