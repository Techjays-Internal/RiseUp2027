# VerdictIQ

**Extraction reads your documents. VerdictIQ decides if they're right.**

VerdictIQ is an AI decision layer. It sits on top of any document extractor. It takes the extracted facts from agreements (contracts, amendments) and claims (invoices, credit notes) and returns one explained verdict per claim.

This is the Week 1 project of the *Rise Up 2027 — Engineering track* bootcamp (Week 1 Frameworks, Week 2 Harness, Week 3 Evals). Status as of 2026-12-04: Week 1.

---

## Problem

Companies sign agreements with agreed prices, terms and discounts. Then invoices and claims arrive that do not match those agreements. Some mismatches are real overcharges. Many are not: an amendment changed the rate, a credit note cancelled the difference, or a small rounding gap is inside tolerance. Checking this by hand is slow, so most teams check a sample or nothing at all. Money leaks after signature. Extraction tools (OCR, invoice capture, contract AI) are now good and cheap. What still differs per business is the rules and the decisions. Every vertical (freight audit, accounts payable, retail deductions) has rebuilt the same decision engine on its own.

**Evidence**

- WorldCC and Ironclad report that organisations lose about **11% of contract value after signature**. An older WorldCC/Deloitte study (2023) put the figure at **8.6%**.
  [WorldCC — Closing the Procurement Value Gap](https://info.worldcc.com/closing-the-procurement-value-gap) ·
  [Press release](https://news.marketersmedia.com/worldcc-and-ironclad-report-reveals-organizations-lose-an-average-11percent-of-contract-value-after-signature/89182773)
- Kraft Heinz recovers about **$124M per year** of invalid retailer deductions using 45 retailer-specific AI agents.
  [HighRadius case study](https://www.highradius.com/resources/case-studies/kraft-heinz-dms/)
- Asurion processes about 30k PO invoices per year, and about **90% hit an exception**. It kept its existing capture/OCR tool and added an agent only on the exception queue. Touchless processing went from **under 20% to over 70%**.
  [Microsoft customer story, via beri.net](https://www.beri.net/article/asurion-copilot-studio-invoice-exception-agent-touchless-ap-20-to-70-percent-dynamics-365-finance)
- A food manufacturer's freight forwarders billed above contract rates: about **$20,250 overbilled across 36 of 488 invoices**.
  [Portcast case study](https://www.portcast.io/customers/freight-audit-automation-case-study-for-a-food-manufacturer)

**Honesty note:** these numbers are published by vendors or industry bodies with a commercial interest. We use them to show the problem is real and recurring, not as exact market sizes. The Asurion case is the clearest pattern for this project: keep the extractor, add a decision layer on the exceptions.

---

## Who it's for and what "done" looks like

**Users**

- Finance, procurement and audit teams who check invoices and claims against agreements.
- Services teams who build these checks for clients and want one reusable engine instead of a new one per client.

**Done means:** every invoice gets exactly one verdict, with:

- the cited evidence (document, page, field, raw text),
- the overcharge amount when there is one,
- a trace of every step the system took.

### Verdicts

| Verdict | Meaning |
|---|---|
| `PASS` | All rules are satisfied. |
| `PASS_EXPLAINED` | A rule failed, but a valid reason explains it (for example an amendment or a credit note). |
| `MISMATCH` | A real problem, with evidence. |
| `NEEDS_REVIEW` | The evidence conflicts. A human must decide. |
| `CANNOT_CHECK` | Required data is missing (for example, no contract for this vendor). |

---

## Why an agent and not a single LLM call

Most mismatches are not real overcharges. To decide, you must connect several documents (invoice, contract, amendments, credit notes), run exact checks, and then investigate failures step by step: is there an amendment in force on the invoice date? Is there a credit note? Is the gap inside tolerance? A single prompt cannot do exact arithmetic reliably, cannot be audited step by step, and cannot branch on what it finds. VerdictIQ splits the work. Deterministic Python does the checks. A bounded LLM loop chooses what to look at next. Code decides whether the evidence explains the failure. Every step is traced.

---

## Example inputs and expected behaviour

All data is synthetic. Vendors are fictional (Northwind Freight, Contoso Retail, Fabrikam Shipping).

| Case | Input | Expected verdict | What happens |
|---|---|---|---|
| `case_01` | Clean invoice, rate and totals match the contract. | `PASS` | All rules pass. No investigation. |
| `case_04` | Invoice rate is above the contract rate. No amendment, no credit note. | `MISMATCH` | R1 fails. Investigation finds nothing that explains it. Overcharge amount is reported. |
| `case_12` | Invoice rate is above the base contract rate, but an amendment in force raised the rate. | `PASS_EXPLAINED` | R1 fails against the base rate. Investigation finds the amendment. Code confirms it covers the invoice date and rate. |
| `case_14` | Invoice overcharges, but a credit note cancels the difference. | `PASS_EXPLAINED` | R1 fails. Investigation finds the credit note. Code confirms the credit covers the gap. |
| `case_15` | Two amendments with the same effective date and different rates. | `NEEDS_REVIEW` | Precedence cannot pick one. VerdictIQ does not guess. |

The full golden set has 15 cases. See [EVALS.md](EVALS.md).

---

## Architecture

VerdictIQ is a LangGraph `StateGraph` with fixed stages and one bounded agentic step.

```
              +------------+
              | load_facts |   adapters/facts_json.py -> Pydantic models with Source
              +-----+------+
                    |
              +-----v------+   no contract for vendor/contract no.
              |  connect   |----------------------------------+
              +-----+------+                                  |
                    |                                         |
              +-----v------+                                  |
              | check_rules|   deterministic rule templates   |
              +-----+------+                                  |
                    |                                         |
        any investigable failure?                             |
           yes |            | no                              |
     +---------v--------+   |                                 |
     |   investigate    |   |                                 |
     | (max 4 steps,    |   |                                 |
     |  loop detection) |   |                                 |
     +---------+--------+   |                                 |
               |            |                                 |
              +v------------v+                                |
              |    verdict   |<-------------------------------+  (CANNOT_CHECK)
              +------+-------+
                     |
              +------v-------+
              |    report    |   LLM explanation, numbers checked against evidence
              +--------------+

  Every node, LLM call and tool call -> runs/<run_id>.jsonl  (+ Rich live view)
```

**Nodes**

- **load_facts** reads a case folder of JSON in the extracted-facts shape into Pydantic models. Every fact carries a `Source` (doc, page, field, raw text). This adapter is the plug point for any extractor. Extraction itself is out of scope.
- **connect** links invoice -> contract (by vendor and contract number) -> amendments -> credit notes. If no contract is found, the run goes straight to `verdict` with `CANNOT_CHECK`.
- **check_rules** runs deterministic Python rule templates from a rule pack (`rules.yaml`). R1 compares against the **base** contract rate on purpose (see [DECISIONS.md](DECISIONS.md)).
- **investigate** runs only for failed, investigable rules. The LLM replies in JSON and picks one action from a menu: `find_amendment`, `find_credit_note`, `apply_tolerance`, `conclude`. Our code runs the action in plain Python, records the observation, and loops. Maximum 4 steps, with loop detection. `find_amendment` applies precedence: only amendments effective on or before the invoice date count; the latest effective date wins; two amendments on the same date with different rates are a conflict (`NEEDS_REVIEW`). **The LLM chooses what to look at. Code decides whether the evidence explains the failure. The LLM never decides pass/fail.**
- **verdict** is plain code: `CANNOT_CHECK` if no contract; `MISMATCH` if any failure is unexplained; `NEEDS_REVIEW` if there is a conflict and no hard mismatch; `PASS_EXPLAINED` if every failure is explained; otherwise `PASS`.
- **report** asks the LLM for a 2–4 sentence explanation using only the evidence. Every number in the text is checked against the evidence. If any number is not in the evidence, VerdictIQ falls back to a template explanation.

**Rule packs on top of any extractor**

```
  +--------------------+   +--------------------+   +--------------------+
  | Pack: freight      |   | Pack: supplier inv |   | Pack: retail       |
  | rate card (Week 1) |   | vs PO (later)      |   | deductions (later) |
  +---------+----------+   +---------+----------+   +---------+----------+
            |                        |                        |
  +---------v------------------------v------------------------v----------+
  |  VerdictIQ engine: connect -> rule templates -> investigate ->        |
  |  verdict -> report, with traces                                       |
  +----------------------------------+------------------------------------+
                                     |
  +----------------------------------v------------------------------------+
  |  Facts adapter (extracted-facts JSON with Source per field)           |
  +----------------------------------+------------------------------------+
                                     |
  +----------------------------------v------------------------------------+
  |  Any extractor: OCR, invoice capture, contract AI ... (out of scope)  |
  +-----------------------------------------------------------------------+
```

**Rule templates:** `compare`, `tolerance`, `must_exist`, `cross_doc_match`, `calculation`, `date_window`, `lookup` (stub), `uniqueness`.

**Freight rate card pack (`packs/freight_ratecard/`)**

| Rule | Check |
|---|---|
| R1 | Invoice rate <= contract rate (1% tolerance) |
| R2 | Quantity x rate = line amount (±$1) |
| R3 | Total = sum of lines + tax (±$1) |
| R4 | Invoice number is unique per vendor (checked against a ledger) |
| R5 | Invoice date is inside the contract term |
| R6 | Contract number is present |
| R7 | Vendor matches the contract |

Precedence rules live in `packs/freight_ratecard/precedence.yaml`.

---

## Setup

### 1. Python

Python 3.11 or newer.

With uv:

```bash
uv venv
uv pip install -e ".[dev]"
# then activate it (or prefix every command with `uv run`):
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
```

Or with plain venv and pip:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. LLM access via SubAPI

VerdictIQ calls an OpenAI-compatible endpoint. For this bootcamp we use [SubAPI](https://github.com/arjun-techjays/subAPI), a local gateway that runs the Claude Code CLI under the team subscription.

In the SubAPI folder:

```bash
# needs Node 22+
claude auth login
cp .env.example .env
npm run doctor
npm start
```

SubAPI listens on `http://127.0.0.1:8787/v1`. SubAPI is documented for macOS/Linux; we ran it on Windows 11 (Node 26, Claude Code 2.1.336) with `npm run doctor` and `npm start` and it worked for every eval.

You do not need SubAPI to try VerdictIQ. Use mock mode (`--llm mock`).

### 3. Environment

```bash
cp .env.example .env
```

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_BASE_URL` | `http://127.0.0.1:8787/v1` | SubAPI endpoint |
| `OPENAI_API_KEY` | `local-dev` | SubAPI local key (not a secret) |
| `OPENAI_MODEL` | `claude` | `claude` (Sonnet, low effort) or `claude/haiku` for cheap calls |
| `VERDICTIQ_LLM` | `subapi` | `subapi` or `mock` |
| `VERDICTIQ_COST_INPUT_PER_MTOK` | `3.0` | API-equivalent cost estimate, USD per million input tokens |
| `VERDICTIQ_COST_OUTPUT_PER_MTOK` | `15.0` | API-equivalent cost estimate, USD per million output tokens |

Cost figures are an API-equivalent estimate. The actual marginal cost under the subscription is $0.

---

## Usage

```bash
# Generate the 15 synthetic freight cases (fixed seed)
verdictiq generate --pack freight_ratecard --seed 42

# Run one case
verdictiq run --pack freight_ratecard --case case_04

# Run the golden set and print metrics
verdictiq eval --pack freight_ratecard

# Replay a trace
verdictiq show-trace runs/<run_id>.jsonl

# The same investigation written as a hand-rolled loop (no LangGraph), for comparison
verdictiq raw-loop --case case_04

# Tests
pytest
```

**Mock mode.** Add `--llm mock` to `run`, `eval` or `raw-loop` (or set `VERDICTIQ_LLM=mock`). Mock mode uses a deterministic fake LLM: it tries `find_amendment`, then `find_credit_note`, then `conclude`, and uses the template explanation. Tests and smoke runs need no SubAPI. Mock results prove the pipeline works. Only SubAPI runs prove the agent's own choices.

If SubAPI is not running, the CLI prints:

```
LLM endpoint not reachable at <url> — start SubAPI (`npm start` in the subAPI folder) and retry.
```

**Demo**

```bash
verdictiq run --pack freight_ratecard --case case_01   # clean invoice -> PASS
verdictiq run --pack freight_ratecard --case case_04   # rate above contract -> MISMATCH
```

---

## Plugging in your own extractor

VerdictIQ reads one JSON shape per document (the Pydantic models in `src/verdictiq/models.py`). Today a customer writes a small mapper from their extractor's output to that shape. `examples/extractors/` has a working one for an Azure-Document-Intelligence-style invoice, a generic LLM extraction, and an ERP CSV rate card:

```bash
python examples/extractors/map_to_verdictiq.py --help
```

The mapper has to make explicit judgement calls (equipment codes like `40'HQ` -> `40HC`, port names vs UN/LOCODEs, MM/DD vs DD/MM dates, `$` meaning USD, a missing contract number). They are listed in `examples/extractors/README.md`.

Known gap (Week 2): the extractor's confidence score has nowhere to go yet, so an OCR misread (2150 read as 2750) becomes a confident MISMATCH. Planned: a per-field contract (`value`, `raw`, `confidence`, `page`, `bbox`) where a failing rule on a low-confidence field gives NEEDS_REVIEW ("possible extraction error") instead of MISMATCH.

---

## Results

Two suites, 40 cases. `freight` (15) is generated by our seeded generator. `freight_qa` (25) was **written by an independent QA pass** that set every expected verdict before running anything (see `data/cases/freight_qa/README.md`). Run on 2026-12-04, Windows 11, SubAPI -> Claude Code CLI, model `claude` (Sonnet, low effort).

| Metric | Real model (SubAPI), 40 cases | Mock, 40 cases |
|---|---|---|
| Verdict accuracy | 40/40 (golden 15/15, QA 25/25) | 40/40 |
| Failed-rules / overcharge accuracy | 100% / 100% | 100% / 100% |
| False-alarm rate (innocent flagged MISMATCH) | 0% | 0% |
| Missed-mismatch rate | 0% | 0% |
| Errors | 0 | 0 |
| Avg / p95 latency per case | 17.5 s / 38.9 s | ~13 ms |
| Avg tokens per case | 3,937 | 0 |
| LLM calls (40 cases) | 98 | 85 |
| Est. cost, API-equivalent | $0.61 total (~$0.015/case) | $0 |

**How we know it works (not just on our own data).**
- First real run: 15/15 on generated cases. An independent QA pass then wrote 25 cases from `rules.md` alone and scored the build **20/25**. Two of the misses were silent wrong PASSes (an amendment that *lowers* the rate; EUR invoice vs USD contract). See DECISIONS.md "Independent QA round and fixes".
- After fixes, a second independent QA pass built **44 more cases of its own** (not in the repo): all 10 earlier bugs were confirmed fixed, with no false alarms on legitimate invoices (credit lines, raised-rate amendments billed correctly, boundary dates, EUR/EUR).
- In every case, the bad-LLM tests (garbage JSON, timeouts, 429s, budget exhausted, prompt injection, contradicting explanations) produced a safe verdict, never a wrong PASS.

Where the time goes: ~6-8 s per SubAPI call (CLI start-up + ~0.8k token overhead). Clean invoices: 1 call (explanation). Explained by amendment/conflict: 2 calls (the code stops as soon as the evidence decides). Unexplained overcharge: 5 calls.

Caveat: still synthetic, fictional data and one pack. Week 3 grows this to 50+ cases with a held-out split and a weakened-agent check.

Reports: `evals/reports/sample_subapi_40cases_2026-12-04.md`, `evals/reports/sample_mock_40cases_2026-12-04.md` (first 15-case run: `sample_subapi_2026-12-04.md`). Sample trace: `runs/sample/case_04_subapi.jsonl`.

Run one suite: `verdictiq eval --suite golden` or `--suite qa`.

---

## Repo map

```
src/verdictiq/
  cli.py              Typer CLI (generate, run, eval, show-trace, raw-loop)
  models.py           Pydantic models: facts, Source, rule results, verdicts
  adapters/
    facts_json.py     Extracted-facts JSON -> models (the extractor plug point)
  config.py           Settings from env / .env
  llm.py              SubAPI client (JSON mode, 429 retry, usage capture) + deterministic mock
  trace.py            TraceEvent, JSONL writer, Rich live printer
  graph.py            LangGraph StateGraph: load_facts, connect, check_rules, investigate, verdict, report
  agent/investigate.py  Bounded explain-first loop (max 4 steps, loop detection) + actions
  raw_loop.py         Hand-written loop with no framework, for comparison
  rules/              normalize.py, templates.py (rule templates), engine.py (pack loader + runner)
data/generator.py     Seeded synthetic case generator
evals/run_evals.py    Eval runner: table, metrics, evals/reports/<timestamp>.json + .md
packs/
  freight_ratecard/   rules.yaml, rules.md (source), precedence.yaml
data/cases/freight/   case_01 .. case_15 (synthetic, seeded)
evals/reports/        Eval reports
runs/                 JSONL traces (runs/sample/ is kept in git)
tests/                pytest suite
docs/superpowers/specs/2026-12-04-verdictiq-design.md   Design doc
DECISIONS.md          Decision log
EVALS.md              Eval approach and metrics
```

---

## Known limitations

- **Synthetic data only.** 15 seeded cases. They show the logic works. They do not show how it performs on real documents.
- **Extraction is out of scope.** VerdictIQ trusts the facts it is given. Bad extraction gives bad verdicts.
- **One pack.** Only the freight rate card pack exists. The `lookup` template is a stub.
- **SubAPI constraints.** Chat Completions only. No native tool calling, no sampling parameters (temperature etc. are rejected). We use JSON mode and validate with Pydantic. Each call carries about 0.8k tokens of overhead.
- **Windows.** SubAPI is documented for macOS/Linux. On 2026-12-04 it ran fine on Windows 11 (Node 26, Claude Code 2.1.336) for the full eval; Codex was not tested.
- **Small eval set.** 15 cases, no held-out split yet. Numbers will move as the set grows.
- **No human approval step yet.** VerdictIQ does not send anything. Disputes are a Week 2 item.
- **Cost is an estimate.** Reported cost is API-equivalent, not what we pay.

---

## Roadmap

**Week 2 — Harness**

- Human approval interrupt before any dispute email.
- Dispute draft generation.
- Step and cost caps per run.
- Retry and timeout hardening.
- Loop detection tests.
- Prompt-injection case: instructions hidden in invoice notes.
- Context trimming.

**Week 3 — Evals**

- 50+ cases with a dev / held-out split.
- LLM-as-judge for explanation quality, checked against hand labels.
- Trajectory checks (did the agent look in the right places, in a sensible order).
- Weakened-agent check: disable `investigate`. False alarms must rise. If they do not, the eval is not measuring the agent.
- Expand [EVALS.md](EVALS.md).

**Later**

- Compile rules from `rules.md` into `rules.yaml`, with human confirmation.
- Turn reviewer decisions into proposed new rules.
- Second and third packs: supplier invoice vs PO; retailer deduction vs promotion agreement.
