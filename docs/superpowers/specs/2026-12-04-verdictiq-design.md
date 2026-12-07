# VerdictIQ — Design

Date: 2026-12-04 · Status: Week 1 design · Bootcamp: Rise Up 2027 — Engineering track

> Extraction reads your documents. VerdictIQ decides if they're right.

## Intent and why

Companies lose money after a contract is signed. Invoices and claims drift from agreed terms, and teams cannot check them all by hand. Vendor-published reports put the loss at about 8.6–11% of contract value (WorldCC/Deloitte 2023; WorldCC/Ironclad). Public cases (Kraft Heinz deductions, Asurion invoice exceptions, a freight overbilling audit by Portcast) show the same shape: extraction is solved, the decision is not. Each vertical rebuilt its own decision engine.

VerdictIQ is that decision engine, built once. It takes extracted facts from agreements and claims and returns one explained verdict per claim, with cited evidence and a trace. Business rules live in swappable rule packs.

Most mismatches are not real overcharges. An amendment, a credit note or a rounding tolerance often explains them. The value is in telling the difference, with evidence, so humans only see real problems and true conflicts.

## Goals

- Every invoice gets exactly one verdict: `PASS`, `PASS_EXPLAINED`, `MISMATCH`, `NEEDS_REVIEW` or `CANNOT_CHECK`.
- Every verdict cites evidence (doc, page, field, raw text) and states the overcharge amount when there is one.
- Every run writes a full trace (nodes, LLM calls, actions, tokens, latency, estimated cost, errors) to `runs/<run_id>.jsonl`.
- Rules are deterministic and configured by a rule pack. Week 1 pack: freight rate card.
- Runs work with a real LLM (SubAPI) or a deterministic mock.
- A 15-case golden set with an `eval` command that reports accuracy, false-alarm rate, missed-mismatch rate, latency and tokens.

## Non-goals

- **Extraction.** No OCR or PDF parsing. Input is extracted-facts JSON. The facts adapter is the plug point.
- **UI.** CLI and Rich terminal view only.
- **Sending email or disputes.** Nothing leaves the system in Week 1. Dispute drafts with human approval come in Week 2.

## Anti-goals

Things we will actively avoid, even if they look convenient:

- **The LLM deciding pass/fail.** The LLM chooses where to look and writes the explanation. Code checks rules, judges evidence and sets the verdict.
- **Guessing on conflicts.** If two valid amendments disagree (same effective date, different rates), the verdict is `NEEDS_REVIEW`. We do not pick one.

## Constraints

- **LLM via SubAPI.** Local OpenAI-compatible gateway over the Claude Code CLI. Chat Completions only. No sampling parameters (rejected with 400). No unknown fields. Tool calling is emulated and cannot combine with `response_format`. Stateless, ~0.8k tokens overhead per call. Built for macOS/Linux; Windows to be verified.
- **Synthetic data only.** Fictional vendors (Northwind Freight, Contoso Retail, Fabrikam Shipping). Faker with a fixed seed. No real client data.
- **Public repo.** No secrets, no real names, no personal emails. `.env` is ignored.
- **No git push** by agents. The lead owns commits.
- **Time.** One bootcamp week for Week 1.

## Approaches considered

### A. LangGraph graph with deterministic rules and a bounded LLM investigation — **chosen**

`load_facts -> connect -> check_rules -> [investigate] -> verdict -> report`. `connect` short-circuits to `verdict` (`CANNOT_CHECK`) if no contract is found. `investigate` runs only for failed investigable rules: the LLM returns JSON choosing one of `find_amendment`, `find_credit_note`, `apply_tolerance`, `conclude`; code runs it and records the observation; max 4 steps with loop detection. `report` checks every number in the LLM text against evidence and falls back to a template.

Why: exact checks are exact, every step is traceable, and branching is explicit. LangGraph interrupts give the Week 2 approval gate. Explicit nodes make trajectory evals simple.

### B. Single LLM call per invoice — **rejected**

Send all documents in one prompt and ask for a verdict. Rejected because LLMs are unreliable at exact arithmetic, the reasoning cannot be audited step by step, and the prompt cannot branch on what it finds (for example, look for a credit note only after an amendment fails to explain the gap).

### C. Native tool-calling agent — **rejected**

Give the LLM tools and let it loop (for example with the OpenAI Agents SDK). Rejected because SubAPI only emulates tool calling, rejects `strict`, and cannot combine tools with JSON mode. The loop would also be implicit and harder to bound and trace. We get the same behaviour with JSON-mode action selection and our own loop.

## The two design calls

### 1. R1 compares against the base contract rate (case 13)

Case 13 has a stale amendment A1 and a newer amendment A2. If R1 used a pre-resolved "effective rate", the invoice would pass silently and nobody would see which amendment applied. So R1 checks the **base** rate. When it fails, `investigate` calls `find_amendment`, which applies precedence from `packs/freight_ratecard/precedence.yaml`:

1. Only amendments effective on or before the invoice date count.
2. The latest effective date wins.
3. Same effective date with different rates is a conflict -> `NEEDS_REVIEW` (case 15).

Result: amended invoices come out `PASS_EXPLAINED` with the winning amendment cited. Cost: one more LLM step per amended invoice. Benefit: the "disable investigate" check in Week 3 becomes meaningful.

### 2. Uniqueness uses a per-case `ledger.json`

R4 (invoice number unique per vendor) needs history. Each case folder may include a `ledger.json` of previously seen invoice numbers. This keeps cases independent and repeatable, and avoids order-dependent tests. In production, the ledger would come from the AP system; the `uniqueness` template does not change.

## Left to the builder

- Exact Pydantic shapes for facts, `Source`, rule results, observations and graph state.
- The JSON schema and prompt for the `investigate` action choice and the `report` explanation.
- Loop detection details (for example, same action with same arguments twice -> stop).
- How `apply_tolerance` interacts with each rule's own tolerance.
- How the overcharge amount is computed when several lines fail.
- Trace event schema and the Rich live view layout.
- Eval report format in `evals/reports/`.
- The raw-loop comparison (`verdictiq raw-loop`), written generically.
