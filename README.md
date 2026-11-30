# AP Invoice Agent

An agent that checks incoming vendor invoices against purchase orders, goods receipts and
payment history, and decides whether each one can be paid.

Built for Rise Up 2027 (engineering track): week 1 frameworks → week 2 harness → week 3 evals.
All data is synthetic.

## Problem

**User.** An accounts-payable (AP) clerk at a mid-size company. They get a steady stream of
vendor invoices as PDFs, in whatever layout each vendor uses.

**Task.** Before an invoice is paid, the clerk has to match it to the company's records:
is the vendor known and in good standing, have we paid this invoice already, which purchase
order (PO) does it belong to, do prices match the PO, did we actually receive what we're being
billed for, and do the numbers add up. Most invoices are clean; the clerk's real job is to
catch the ones that aren't.

**What the agent does.** Reads the invoice, looks up what it needs, and returns one of:

| Decision | Meaning |
|---|---|
| `APPROVE` | Everything matches. Safe to pay. |
| `HOLD` | Something needs a person: price above PO, billed more than received, no matching PO, closed PO, item not on PO, arithmetic wrong. |
| `REJECT` | Must not be paid: unknown vendor, blocked vendor, duplicate invoice. |

Each decision comes with reason codes, the vendor and PO it matched, and a one-line
explanation for the clerk. The full rules are in
[`src/invoice_agent/policy.py`](src/invoice_agent/policy.py).

**What "done" looks like.** For every invoice, the decision and reason codes match what a
careful clerk would conclude under the policy. A wrong `APPROVE` is the costly error
(money goes out), so it matters more than a needless `HOLD`. The clerk can see every step
the agent took (trace) to trust or override it.

### Why an agent and not a single LLM call?

The model can't see the company's records, so one call can only extract fields; it can't
decide. Which records it needs depends on what's on the page: a missing PO number means
searching the vendor's open POs, a vendor name that doesn't match the master means falling
back to the tax ID, a closed PO or unknown vendor ends the check early. A fixed pipeline
could do the lookups, but it would have to handle every vendor's layout and every
missing-field case with hand-written parsing. The agent reads any layout and decides which
lookups to make, while the lookups and final decision stay structured and checkable.

## Architecture

```
                 invoice PDF (any layout)
                          │
                          ▼
   ┌──────────── LangGraph run (engines/langgraph_agent.py) ────────────┐
   │                                                                    │
   │  START ─▶ [model] ── tool calls ──▶ [tools] ── decision accepted ─▶ END
   │             ▲  │                      │                            │
   │             │  └─ prose, no call ─▶ [nudge]                        │
   │             └──── tool results ───────┘                            │
   │                                                                    │
   │  [tools] read_invoice · lookup_vendor (+ duplicate check)          │
   │          · get_purchase_order        → read-only SQLite AP system  │
   │          submit_decision             → harness checks, in code:    │
   │              schema and reason codes; every reported figure is     │
   │              on the invoice; arithmetic recomputed. Wrong → the    │
   │              decision goes back to the model with the mismatch.    │
   │                                                                    │
   │  Stop: valid decision, or AGENT_MAX_STEPS model calls (default 12) │
   └────────────────────────────────────────────────────────────────────┘
        │                                   │
        ▼                                   ▼
  OpenAI-compatible endpoint          traces/<run-id>.json
  (SubAPI → Claude; Ollama)           every model call and tool call,
  model chosen in .env only           with tokens and latency
```

The model reads the page and decides what to fetch; code does anything that can be computed
(lookups, arithmetic, decision validation). The policy text in `policy.py` drives both the
system prompt and the eval labels.

## Example cases

Five of the eval cases, with the behaviour we expect:

| Case | Invoice | Expected |
|---|---|---|
| `case-001` | Matches its PO and goods receipt exactly | `APPROVE` |
| `case-002` | No PO number printed; the vendor has exactly one open PO with these items | `APPROVE`, agent finds the PO itself |
| `case-003` | One unit price 8–20 % above the PO price | `HOLD`, `PRICE_MISMATCH` |
| `case-004` | Same vendor + invoice number was already paid | `REJECT`, `DUPLICATE_INVOICE` |
| `case-005` | Vendor is not in the vendor master | `REJECT`, `UNKNOWN_VENDOR` |

All cases are in [`evals/cases.jsonl`](evals/cases.jsonl).

## Setup

Requirements: [uv](https://docs.astral.sh/uv/), plus one OpenAI-compatible model endpoint
with tool calling.

```sh
uv sync
cp .env.example .env        # then point it at your model endpoint
```

Model endpoint options (configured in `.env`, no code change):

- **SubAPI** (default, dev): a local OpenAI-compatible gateway over a Claude subscription.
  Clone <https://github.com/arjun-techjays/subAPI>, follow its quick start, `npm start`.
  **It must be running whenever the agent or the evals run.** Check it with
  `curl http://127.0.0.1:8787/health` (expect `"status":"ok"`).
- **Ollama** (open source): `ollama serve`, `ollama pull qwen3:4b`, then use the Ollama
  lines in `.env.example`. It works, but slowly: about 400 s per invoice on an 8 GB laptop
  (see DECISIONS.md, "Local model, second check"). Use SubAPI for runs and evals.

The synthetic data (`data/ap.db`, `data/invoices/*.pdf`, `evals/cases.jsonl`) is committed.
To rebuild it from the seed: `uv run invoice-agent generate` (byte-identical output).

Check the setup before running anything:

```sh
uv run invoice-agent check --live   # settings, data, endpoint reachable, one tiny model call
```

It prints ✓ or ✗ per item, with the fix for anything that fails.

## Run the tests

```sh
uv run pytest        # 20 tests, under a second, no model or network needed
```

They cover the labels (rebuilt from the seed, they must match `evals/cases.jsonl`), the tools
against the synthetic AP database, every harness check on `submit_decision` (invented figures,
wrong arithmetic, inconsistent decisions), and the agent loop in both engines driven by a
scripted fake model (finding the PO, a wrong decision sent back and fixed, the step limit).

## Run the agent

```sh
uv run invoice-agent run data/invoices/case-003.pdf
```

Runs on LangGraph by default (`--engine raw` for the hand-written loop). Prints each step as it happens, then the decision. Every run writes a full trace to
`traces/<run-id>.json`: each model call (tokens, latency, tool calls requested) and each tool
call (arguments, result, error, latency).

## Run the evals

```sh
uv run invoice-agent eval                  # all cases
uv run invoice-agent eval --cases 1-5      # a subset
uv run invoice-agent eval --engine raw     # the hand-written baseline loop
```

A case passes when the decision and the set of reason codes both match
[`evals/cases.jsonl`](evals/cases.jsonl). Vendor and PO matches are reported alongside.
Per-case results go to `eval_results/`, full traces to `traces/`.
Engines: `langgraph` (default) and `raw`, the hand-written loop it replaced. Why LangGraph: see DECISIONS.md.

## Week 1 results

Latest full run (4 Dec 2026, LangGraph, Claude Sonnet via SubAPI): **15/15 passed**, vendor and
PO matched on every case, about 3.3 model calls and 19k input tokens per invoice
(`eval_results/20261204T055337-langgraph-claude.jsonl`). The three earlier runs on 1 Dec
were also 15/15 each.

Two traces are kept in [`docs/sample-traces/`](docs/sample-traces/) as examples of what every
run records:

- `case-002-finds-po.json`: no PO number on the invoice; the agent finds the vendor’s one
  matching open PO and approves.
- `case-014-arithmetic-bounce.json`: the agent tries to approve an invoice whose total is
  10.00 too high, the harness sends the decision back with the exact mismatch, and the agent
  holds it with `MATH_ERROR`.

How we got here (raw loop first, three frameworks shortlisted, two spiked, LangGraph chosen,
the arithmetic guard) is in [DECISIONS.md](DECISIONS.md), with the numbers for each step.

## Taking it beyond the bootcamp

Already built so it can scale:

- **Stateless runs.** Each invoice is one independent run with its own trace, so throughput
  grows by running more workers (the eval runner already runs cases in parallel).
- **Model behind config.** Any OpenAI-compatible endpoint; moving from SubAPI to a production
  API is a `.env` change.
- **One company-specific layer.** Only the three lookup tools in `tools.py` touch the AP
  system. Swapping SQLite for an ERP or AP API keeps the same functions and everything above them.
- **Checks in code, not in the prompt.** Decision rules and arithmetic are validated by the
  harness, so they are auditable and don’t change when the model does.
- **Policy as a single source.** `policy.py` drives the prompt and the eval labels; a policy
  change is one file plus a regenerated eval set.

Not built yet (planned for weeks 2–3, or needed for a client product): a queue with worker
processes and per-run step and cost caps; LangGraph checkpointing for resumable runs and a
confirm step before anything is posted to a ledger; a human review screen for HOLDs; OCR for
scanned invoices; traces shipped to a store for cost and latency dashboards; the eval set run as
a regression gate in CI.

## Project layout

```
src/invoice_agent/
  policy.py     decision rules, reason codes (single source for prompt, tools, labels)
  prompts.py    system prompt
  tools.py      read_invoice, lookup_vendor (incl. duplicate check), get_purchase_order,
                submit_decision; schemas + argument checks
  engines/      LangGraph agent (default)
  raw_loop.py   hand-written baseline loop (no framework)
  evals.py      pass/fail eval runner
  trace.py      per-run step trace
  datagen.py    synthetic AP data, invoice PDFs, labelled cases
  cli.py        `invoice-agent check | generate | run | eval`
tests/          20 offline tests (no model needed): labels, tools, harness checks, agent loop
data/           generated SQLite AP database + invoice PDFs
evals/          labelled cases
eval_results/   per-case results of each eval run
docs/sample-traces/  two example run traces
DECISIONS.md    dated design decisions
```
