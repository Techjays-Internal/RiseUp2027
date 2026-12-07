# Strategy: where agents earn their place, and how we prove it

Builds on [WEEK3_SCOPE.md](WEEK3_SCOPE.md). Facts below come from the Week 1 evidence in
`evals/evidence/` and `spikes/FINDINGS.md`; trend claims are from general knowledge and should be re-checked.

## 1. Honest diagnosis of today's agent

- The current task (summarise, look up one invoice, check a GSTIN) is **a deterministic problem**. The tools
  already contain all the logic; the model picks a tool and rephrases the output.
- Evidence: Haiku scores 19/19, same as Sonnet (~7.7k vs ~7.9k tokens). If a small model is enough, most of
  the "intelligence" is not in the model.
- Tokens are mostly **input**: `reconciliation_summary` returns every issue as JSON, and history is re-sent each
  model call (2 to 3 calls per question). That is the first cost lever.
- Conclusion: to justify an agent, and to make a meaningful comparison, we need to add work where
  deterministic code genuinely runs out. Otherwise the benchmark would only show "code is cheapest".

## 2. Does the problem qualify for an agent? A scorecard (reusable for every client)

Score each sub-task; agent only where it scores high on 1-3 and the cost of a wrong answer is bounded (4-5).

| # | Question | Deterministic wins when | Agent wins when |
|---|---|---|---|
| 1 | Is the path known in advance? | fixed steps | the next step depends on what was found |
| 2 | Is the input structured? | schema-bound data | free text, messy names, notices |
| 3 | Is there a single right answer a rule can compute? | yes | needs judgement or ranking of hypotheses |
| 4 | Can the output be verified by code? | yes, so use LLM only as proposer | no, so human review needed |
| 5 | Cost of an error | high and unbounded: keep LLM out of the decision | low, or a human approves |

GST reconciliation split:

| Sub-task | Best approach |
|---|---|
| Exact/normalised matching, tax arithmetic, GSTIN checksum, status | **Deterministic** (done) |
| Residue: no match found, but a human would suspect one (typo'd invoice no, split/merged invoices, vendor re-registered under a new GSTIN, credit notes, amended invoices) | **Agent proposes, code verifies** |
| Explaining a mismatch to a CA associate | **LLM** (templated facts, free-form wording) |
| Drafting vendor follow-ups, grouping by vendor | **LLM + human approval** (never sends) |
| "Will this ITC be at risk?" (Rule 37 180-day, 16(4) deadline, blocked credit) | **Deterministic rules + RAG for citations** |
| Multi-month questions ("which vendors keep failing?") | **Agent over deterministic query tools** |

## 3. The hybrid pattern: cascade with a verifier

```
        deterministic matcher (tier 0, free, ~100% of clean invoices)
                    |  residue (~10-20%)
                    v
        cheap model: classify residue + propose candidate match   (tier 1)
                    |  low confidence only
                    v
        stronger model with search tools (agent loop)             (tier 2)
                    |
                    v
        deterministic VERIFIER: recompute amounts, dates, GSTIN, tolerance
        accept -> marked "AI-suggested, verified"; reject -> human queue
```

Rules: the LLM never writes a status or an amount; a proposal is a pointer (`books B0021 ~ 2B MSE/0049`)
that code checks. This keeps the Week 1 injection defence while adding real agentic power.

## 4. New capability that makes agents necessary (complexity added to GST recon)

Extend the generator + answer key first (the key stays the ground truth), then the tools:

1. **Hard planted cases:** typo'd invoice numbers, one books invoice split into two 2B lines (and the reverse),
   vendor re-registered under a new GSTIN, credit/debit notes, amended invoices (B2BA), reverse-charge rows,
   invoice dated in a different month.
2. **New tools:** `find_candidates(invoice)` (fuzzy by amount/date/vendor), `vendor_history(gstin)`,
   `verify_match(books_ref, b2b_refs)` (the verifier above), `draft_followup(vendor)` (returns text, sends nothing).
3. **Agent jobs:** resolve the residue; group issues per vendor and draft follow-ups; answer cross-month questions.
4. **Optional later:** RAG over GST circulars for cited explanations.

## 5. The benchmark: compare frameworks and strategies on the same task

Same tools, same prompt, same golden set, same gateway. Variants:

| Id | Variant | What it shows |
|---|---|---|
| A | Pure deterministic + templated report | floor for cost/latency; its accuracy ceiling on hard cases |
| B | Single LLM call, all data stuffed in context | "why an agent?"; breaks as data grows |
| C | Raw loop (exists) | framework-free baseline |
| D | LangGraph (exists) | chosen framework |
| E | OpenAI Agents SDK (spike exists) | runner-up |
| F | PydanticAI (not yet spiked) | third shortlisted option |
| G | **Hybrid cascade** (section 3) | the proposed design |

Two kinds of measurement, because they answer different questions:
- **Framework overhead:** run each framework with a *scripted fake model* (fixed responses). Latency then
  isolates framework cost, free of gateway noise. Expect milliseconds; the finding may be that it doesn't matter.
- **End-to-end:** real model, 3 runs each. Record per variant: accuracy per dimension, model calls, tool calls,
  input/output tokens, cost, latency p50/p95, and per-step timing (model vs tool time).

Constraint to state in the report: subAPI adds ~0.8k tokens and seconds per call, so absolute latency/cost
numbers describe this gateway; compare variants relative to each other.

**Trace showcase:** one uniform trace schema (JSONL) emitted by an adapter for every variant, with spans
(run, model call, tool call), tokens and ms on each. A small script renders a side-by-side waterfall of the
same question across variants (HTML page). Adopt OpenTelemetry GenAI span names so traces can be shipped to
Langfuse/Phoenix later without rewriting.

## 6. Cost levers, each tested against accuracy

Change one at a time; keep it only if accuracy holds and cost/latency drops (before/after table).

1. Compact tool output (summary returns counts + top-N + cursor; `lookup` returns needed fields only).
2. Model routing: small model for classify/explain, large for hard residue (Haiku already passed 19/19).
3. Prompt caching for the stable system prompt + tool schemas (provider-side; not available through subAPI,
   so measure on a direct API key if one exists, else document as untested).
4. Fewer model calls: parallel tool calls, early exit when the tool answers directly, a deterministic router
   for questions that map to one tool.
5. Context hygiene: truncate old tool results, cap steps and per-run cost (Week 2 items).
6. Cache deterministic results per dataset hash.
7. Run the verifier before the strong model: only unverified residue pays for tier 2.

## 7. How this extends to every future client project

Turn this repo's shape into a template ("agent bench kit"):

- `domain/`: deterministic core + data generator with answer key (client-specific).
- `tools/`: one Pydantic spec per tool; thin adapters expose it as a LangGraph tool, an Agents SDK tool, or an
  MCP server (so any framework or client can use the same tools).
- `adapters/`: one small file per framework/variant, all returning the same `RunResult`.
- `trace/`: the uniform JSONL schema and the HTML waterfall.
- `evals/`: generated cases, code graders, calibrated judge, `--runs`, `--weaken`, baseline report.
- `AGENT_FIT.md`: the section 2 scorecard filled in per sub-task, so every project starts with "what stays
  code, what is agentic, what needs a human".

The reusable idea for the firm: **generator-with-answer-key + propose/verify + same-task framework bench**.

## 8. Suggested sequencing (reality check: Week 3 is one week)

| Priority | Item | Why |
|---|---|---|
| Must (Week 3 core) | generated 50+ case suite, dev/held-out split, graders, judge agreement, weakened-agent proof, `EVALS.md` | the playbook requirement |
| Should | hard-case generator + `find_candidates`/`verify_match` + hybrid G | gives agents a real job; shows improvement with evidence |
| Should | benchmark A, C, D, G end-to-end; trace waterfall | the comparison you asked for |
| Could | E (spike already written), F, B, framework-overhead test | widen the comparison |
| Later | RAG, cross-month memory, MCP packaging, template extraction | extension story, mostly design for now |

Risks: gateway quota for 3 runs x many variants x 50+ cases; a bigger scope than a week allows. Cut from the
bottom of this table, never from the "Must" row.

## 9. End state: a sellable, customisable product (added)

Two things to hand over, one customer-facing and one internal.

**A. GST Recon Copilot (for CA firms), a demo-ready product, not just a repo**
- Workflow: upload books (CSV) and GSTR-2B (JSON) -> one-click run -> review screen -> approve follow-ups -> export.
- Review screen: per-invoice status with the reason, "AI-suggested, verified" badges, the trace for any answer
  (model calls, tools, tokens, ms), a per-run cost meter, and an approve/reject queue. Nothing is sent without approval.
- Customisable without code (config file or settings page): match tolerance, model/provider (`.env`), vendor
  alias list, follow-up email templates and tone, which tiers of the cascade are enabled, per-run cost cap.
- Multi-client: one workspace per client with its own data, settings and audit log (who approved what, when).
- Trust features CA firms pay for: deterministic numbers, reproducible runs, full audit trail, data stays local.
- Packaging: `docker compose up` or a single command, a seeded demo dataset, and a 5-minute demo script.
- Suggested thin UI: Streamlit or a small FastAPI + page over the existing `run()`; keep it as thin as possible.

**B. Agent Bench Kit (internal, reusable for every client project)**: the template in section 7, with
`AGENT_FIT.md`, the benchmark runner and the trace waterfall. This is the sales proof ("we measure
agent vs code, cost and accuracy before we build") and speeds up the next client.

Added to sequencing: after Must, a **thin UI + config + demo packaging** (priority "Should", ahead of
extra frameworks), because a working in-hand demo beats a wider benchmark.
