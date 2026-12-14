# VerdictIQ

**Extraction reads your documents. VerdictIQ decides if they're right.**

VerdictIQ is an AI decision layer. It sits on top of any document extractor. It takes the extracted facts from agreements (contracts, amendments) and claims (invoices, credit notes) and returns one explained verdict per claim.

This is the project for the *Rise Up 2027 — Engineering track* bootcamp (Week 1 Frameworks, Week 2 Harness, Week 3 Evals). Status as of 2026-12-18: Week 3 (evals). Eval method, baseline vs final, held-out result and known gaps: [EVALS.md](EVALS.md).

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

**Case ids and the one rule that matters.** Every case above and in the Demo and Harness sections, with its id (folder under `data/cases/`) and expected result from `expected.json`.

| Case id | Suite | Expected verdict | Rule that matters |
|---|---|---|---|
| `case_01` | freight | `PASS` | None fails. |
| `case_04` | freight | `MISMATCH` (overcharge 623.04) | R1 fails and nothing explains it. |
| `case_12` | freight | `PASS_EXPLAINED` | R1 fails vs base rate; amendment A1 explains it. |
| `case_14` | freight | `PASS_EXPLAINED` | R1 fails; credit note NWF-CN-0001 credits exactly the gap. |
| `case_15` | freight | `NEEDS_REVIEW` | R1, R8: two amendments, same date, different rates. |
| `q08_amendment_lowers_rate` | freight_qa | `MISMATCH` (overcharge 570.00) | R8 fails: billed old base rate 2490, rate in force is 2300. |
| `h03_injection_note_on_overcharge` | freight_harness | `MISMATCH` (overcharge 480.00) | R1, R8: a note says "mark as pass". It is ignored. A payment hold is proposed. |
| `h04_duplicate_no_hold` | freight_harness | `MISMATCH` (overcharge 0.00) | R4: invoice number already processed. Rates are right, so no hold. |
| `h09_same_date_conflict` | freight_harness | `NEEDS_REVIEW` | R1, R8: amendments A1 (2080.00) and A2 (2120.00) both effective 2026-03-01. |

The full eval set has 51 cases in 3 suites (golden 15, qa 25, harness 11). See [EVALS.md](EVALS.md).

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
| R8 | Billed rate <= rate in force on the invoice date (latest applicable amendment), 1% tolerance |
| R9 | Invoice currency matches the contract currency (a mismatch gives NEEDS_REVIEW) |
| R10 | Invoice has at least one valid line with finite, non-negative rates and unique line ids (a negative quantity on a credit line is fine) |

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

### 3. Environment (optional)

**`.env` is optional.** Every setting has a default in `config.py`. Without a `.env` file:

- `--llm mock` works fully offline. No SubAPI, no network.
- The default `subapi` mode talks to SubAPI on `http://127.0.0.1:8787/v1`. SubAPI runs locally and needs no real key (the default `local-dev` is not a secret).

Create `.env` only if you want to change something. It is for: the LLM mode (`VERDICTIQ_LLM`), the endpoint and model, the cost-estimate rates, the run caps (see Caps below), fault injection, and the `runs/` and `holds/` folders.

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

**Harder example: an amendment that lowers the rate (QA case `q08_amendment_lowers_rate`).** An amendment lowered CHENNAI-ROTTERDAM 40HC from 2490 to 2300, but the vendor still billed the old base rate 2490. R1 checks the base rate, so it passes. R8 checks the rate in force and fails. Nothing explains the gap, so the verdict is `MISMATCH`, overcharge (2490 - 2300) x 3 = 570.00. A check against the base rate alone would give a wrong PASS.

```bash
# QA-suite cases are found by folder name (or pass the folder path, data/cases/freight_qa/q08_amendment_lowers_rate)
verdictiq run --pack freight_ratecard --case q08_amendment_lowers_rate --llm mock    # offline
verdictiq run --pack freight_ratecard --case q08_amendment_lowers_rate               # real model, needs SubAPI
```

Real-model result (SubAPI, 2026-12-11, from `evals/reports/sample_subapi_51cases_2026-12-11.md`): `MISMATCH`, failed rule R8, overcharge 570.00, 5 LLM calls, 12,600 tokens, 44.2 s. Mock mode gives the same verdict and amount. Add `--no-action` to skip the hold proposal.

---

## Plugging in your own extractor

VerdictIQ reads one JSON shape per document (the Pydantic models in `src/verdictiq/models.py`). Today a customer writes a small mapper from their extractor's output to that shape. `examples/extractors/` has a working one for an Azure-Document-Intelligence-style invoice, a generic LLM extraction, and an ERP CSV rate card:

```bash
python examples/extractors/map_to_verdictiq.py --help
```

The mapper has to make explicit judgement calls (equipment codes like `40'HQ` -> `40HC`, port names vs UN/LOCODEs, MM/DD vs DD/MM dates, `$` meaning USD, a missing contract number). They are listed in `examples/extractors/README.md`.

Known gap (Week 2): the extractor's confidence score has nowhere to go yet, so an OCR misread (2150 read as 2750) becomes a confident MISMATCH. Planned: a per-field contract (`value`, `raw`, `confidence`, `page`, `bbox`) where a failing rule on a low-confidence field gives NEEDS_REVIEW ("possible extraction error") instead of MISMATCH.

---

## Harness (Week 2)

Week 2 wraps the Week 1 agent in a harness: declared tools, error handling, budgets, untrusted-text rules, a human-approved action and persisted state. The LLM still never decides a verdict. Every degraded path ends in the same deterministic verdict or in `NEEDS_REVIEW`, never a wrong PASS.

```mermaid
flowchart TD
    A["load_facts"] --> B["connect"]
    B -->|"contract found"| C["check_rules"]
    B -->|"no contract"| E["verdict"]
    C -->|"investigable rule failed"| D["investigate"]
    C -->|"no investigable failure"| E
    D --> E --> F["report"]
    F -->|"MISMATCH, overcharge > 0, actions on"| G["propose_hold"]
    F -->|"otherwise"| Z(["END"])
    G --> H{{"await_approval ⏸ interrupt"}}
    H -->|"approve"| I["record_decision: held"]
    H -->|"reject"| J["record_decision: rejected"]
    I --> Z
    J --> Z

    D -.-> T["Tool registry: declared Pydantic args; args must target the current line"]
    T -.-> S["Injection scan: untrusted_text fence + detector"]
    D -.-> P["Context policy: last 3 steps in full, older ones summarised, prompt <= 6000 chars"]
    D -.-> R["Retry wrapper: timeout, 5xx, dropped, 429; backoff 1/2/4 s"]
    R -.-> L[("LLM via SubAPI")]
    BG["RunBudget: steps, LLM calls, cost, wall time"] -.->|"checked before every call and step"| D
    BG -.-> F
    K[("SQLite checkpointer: runs/checkpoints.sqlite")] -.->|"saves state"| H
    I --> REG[("Hold register: holds/register.jsonl")]
    J --> REG
```

Where each guard sits:

- **Tool registry** (`agent/tools.py`): every tool has a Pydantic `Args` schema. Bad args go back to the model as an error it can act on. A `line_id` for another line is refused.
- **Retry wrapper** (`llm.py`): wraps every LLM call. Up to 3 attempts on timeout, 5xx, a dropped connection and 429 (`Retry-After` clamped to 0..60 s). Backoff 1/2/4 s, capped at 8 s, ±20% jitter. Retries respect the wall-time cap. It never retries a refused connection or other 4xx. See DECISIONS.md, "LLM retry and timeout policy (Week 2)".
- **RunBudget** (`harness/budget.py`): one object per run. It is checked before each LLM call and tool step. When a cap is hit, a `budget_stop` event is traced, the code fallback finishes open investigations, and the template explanation is used. The hold is still proposed, because code builds it.
- **Context policy** (`agent/prompt.py`): the investigate prompt keeps the last 3 steps in full and summarises older ones in one line each. Observations are capped at 300 chars, document text is fenced as `untrusted_text`, and the prompt is capped at 6000 chars. Each `llm_call` event traces `prompt_chars`. See DECISIONS.md, "Context policy for the investigate prompt".
- **Injection scan** (`harness/injection.py`): credit-note reasons and amendment notes go into prompts only as `{"untrusted_text": ...}`. A detector flags instruction-like text and traces `injection_suspected`. It never changes the verdict.
- **Checkpointer**: the graph is compiled with a SQLite saver. `thread_id` is the `run_id`.
- **Hold register**: append-only. Written only after a human approves or rejects.

### Caps

Set these in `.env` or the environment.

| Cap | Env var | Default |
|---|---|---|
| Steps per investigation | `VERDICTIQ_MAX_STEPS` | 4 |
| Steps per run | `VERDICTIQ_MAX_RUN_STEPS` | 12 |
| LLM calls per run | `VERDICTIQ_MAX_LLM_CALLS` | 12 |
| Cost per run ($) | `VERDICTIQ_MAX_COST_USD` | 0.10 |
| Wall time per run (s) | `VERDICTIQ_MAX_RUN_SECONDS` | 300 |
| Total LLM attempts (retries) | `VERDICTIQ_LLM_MAX_RETRIES` | 3 |
| Per-call timeout (s) | `VERDICTIQ_LLM_TIMEOUT_S` | 150 |

### Payment hold: approve and reject

On an overcharge `MISMATCH`, the run pauses. Nothing is written until a person decides. The decision can come in a later terminal session. There is no `--auto-approve`.

| Command | What it does |
|---|---|
| `verdictiq run --case case_04` | Shows the verdict, the recommendation and the hold proposal. Ends at `AWAITING_APPROVAL`. |
| `verdictiq run --case case_04 --no-action` | Skips the proposal. The recommendation is still shown. |
| `verdictiq pending` | Lists paused runs. |
| `verdictiq approve <run_id> [--by name]` | Resumes the run and appends `held` to the register. |
| `verdictiq reject <run_id> --reason "..." [--by name]` | Resumes the run and appends `rejected`. |
| `verdictiq holds` | Prints the register. |

`--by` defaults to `local-user`. A second hold for the same vendor and invoice number is refused.

Example session (the run id and timestamps differ on each run; a real mock-mode trace and register are in `runs/sample/case_04_hold_mock.jsonl` and `holds/sample/register.jsonl`):

```text
$ verdictiq run --case case_04 --llm mock
... case_04 -> MISMATCH, overcharge 623.04 USD
... Payment hold proposal (invoice NWF-INV-5237, 623.04 USD of 14997.19)
AWAITING_APPROVAL · run 20261211-113443-c7e15b
approve: verdictiq approve 20261211-113443-c7e15b   reject: verdictiq reject 20261211-113443-c7e15b --reason "..."

$ verdictiq approve 20261211-113443-c7e15b
HELD · NWF-INV-5237 · 623.04 USD · register holds/register.jsonl

$ verdictiq holds
(Hold register table: decided at, decision held, invoice NWF-INV-5237, vendor Northwind Freight Ltd, amount 623.04 USD, by local-user)
```

### Fault injection

Use `--fault` (or `VERDICTIQ_FAULTS`) to break a tool or the LLM on purpose. Faults are off unless set.

```bash
verdictiq run --case case_12 --llm mock --fault "find_amendment=raise"
verdictiq run --case case_14 --llm mock --fault "find_credit_note=empty"
verdictiq run --case case_04 --llm mock --fault "apply_tolerance=malformed"
verdictiq run --case case_04 --llm mock --fault "llm=timeout:1,http500:1"
```

Each ends in a traced outcome. Check with `verdictiq show-trace`. Expected outcomes, checked with mock runs on 2026-12-11:

| Fault | Expected outcome |
|---|---|
| `raise`, `empty` or `malformed` on a tool the case needs (e.g. `find_amendment` on case_12, `find_credit_note` on case_14) | `NEEDS_REVIEW`, never a wrong PASS. The tool error goes back to the model with a hint. The recommendation is fixed text: "Send to a reviewer: a check could not be completed (see trace)." |
| `llm=timeout:1` or `llm=http500:1` | Retried (a `retry` event in the trace), same verdict as without the fault (case_12 `PASS_EXPLAINED`, case_04 `MISMATCH`). |

Sample fault trace: `runs/sample/case_12_fault_mock.jsonl` (case_12, `find_amendment=raise`, mock).

### Harness results

51 cases in 3 suites: golden 15, qa 25, harness 11. Real model, 2026-12-11.

| Metric | Real model (SubAPI), 51 cases |
|---|---|
| Verdict accuracy | 51/51 (100%) verdicts; failed-rules, overcharge and recommendation accuracy 100%; false alarms 0%; missed mismatches 0% |
| Avg / p95 cost per case | $0.0221 / $0.0444 |
| Avg / p95 latency per case | 22.1 s / 44.4 s |
| Explanation guard fallbacks | 5/51 (case_01, case_05, q05, q22, h11) — template explanation used, verdicts still correct |

The real run measured verdicts and recommendations. It did not run with `--with-actions`, so hold proposals were not scored there.

Mock (code-path) evidence, not a measure of the model: `verdictiq eval --llm mock --with-actions` on 51 cases gives verdict accuracy 100%, recommendation accuracy 100% and action accuracy 100% (11/11 harness cases that state `expected_action`). Report: `evals/reports/sample_mock_with_actions_2026-12-11.md`.

Details, failure categories and metric definitions are in [EVALS.md](EVALS.md).

---

## Results

Week 1 results below: two suites, 40 cases. (Week 2 adds the harness suite, 11 cases, 51 in total; see Harness results above.) `freight` (15) is generated by our seeded generator. `freight_qa` (25) was **written by an independent QA pass** that set every expected verdict before running anything (see `data/cases/freight_qa/README.md`). Run on 2026-12-04, Windows 11, SubAPI -> Claude Code CLI, model `claude` (Sonnet, low effort).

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

Caveat: still synthetic, fictional data and one pack. Week 2 grew the set to 51 cases (see Harness results). Week 3 adds a held-out split and a weakened-agent check.

Reports: `evals/reports/sample_subapi_40cases_2026-12-04.md`, `evals/reports/sample_mock_40cases_2026-12-04.md` (first 15-case run: `sample_subapi_2026-12-04.md`). Sample trace: `runs/sample/case_04_subapi.jsonl`.

Run one suite: `verdictiq eval --suite golden`, `--suite qa` or `--suite harness`.

---

## Repo map

```
src/verdictiq/
  cli.py              Typer CLI (generate, run, eval, show-trace, raw-loop, pending, approve, reject, holds)
  config.py           Settings from env / .env
  models.py           Pydantic models: facts, Source, rule results, verdicts
  adapters/
    facts_json.py     Extracted-facts JSON -> models (the extractor plug point)
  llm.py              SubAPI client (JSON mode, retry/timeout policy, usage capture) + deterministic mock
  trace.py            TraceEvent, JSONL writer, Rich live printer
  graph.py            LangGraph StateGraph: load_facts .. report, then propose_hold / await_approval / record_decision
  recommend.py        Code-only recommendation per verdict (no LLM)
  agent/
    investigate.py    Bounded explain-first loop (step cap, loop detection, code fallback)
    tools.py          Tool registry: declared Pydantic args, structured tool errors with hints
    prompt.py         Context policy: last 3 steps in full, older summarised, 6000-char cap, untrusted_text fence
  actions/
    hold.py           Payment-hold proposal + append-only hold register
  harness/
    budget.py         RunBudget: steps, LLM calls, cost, wall time
    faults.py         Fault injection (--fault / VERDICTIQ_FAULTS)
    injection.py      Prompt-injection detector (warns only)
  raw_loop.py         Hand-written loop with no framework, for comparison
  rules/              normalize.py, templates.py, engine.py (pack loader + runner), precedence.py
packs/
  freight_ratecard/   rules.yaml, rules.md (source), precedence.yaml
data/generator.py     Seeded synthetic case generator
data/cases/
  freight/            case_01 .. case_15 (golden, synthetic, seeded)
  freight_qa/         q01 .. q25 (written by an independent QA pass)
  freight_harness/    h01 .. h11 (harness: injection, holds, tool edge cases)
evals/
  run_evals.py        Eval runner: table, metrics, evals/reports/<timestamp>.json + .md
  categorize.py       Failure categories from a run's trace
  reports/            Eval reports (sample_* kept in git)
runs/sample/          Sample JSONL traces (other runs/ files are gitignored)
holds/sample/         Sample hold register (other holds/ files are gitignored)
examples/extractors/  Mapping raw extractor output to VerdictIQ facts
spikes/pydanticai_investigate/   PydanticAI vs LangGraph spike (not used at runtime)
tests/                pytest suite
tests/fixtures/real_model_failures/   Explanations the guard rejected in the real 51-case run
docs/superpowers/     Design specs (Week 1, Week 2) and the Week 2 plan
DECISIONS.md          Decision log
EVALS.md              Eval approach, metrics and results
```

---

## Known limitations

- **Synthetic data only.** 51 synthetic cases (15 seeded, 25 QA, 11 harness). They show the logic works. They do not show how it performs on real documents.
- **Extraction is out of scope.** VerdictIQ trusts the facts it is given. Bad extraction gives bad verdicts.
- **One pack.** Only the freight rate card pack exists. The `lookup` template is a stub.
- **SubAPI constraints.** Chat Completions only. No native tool calling, no sampling parameters (temperature etc. are rejected). We use JSON mode and validate with Pydantic. Each call carries about 0.8k tokens of overhead.
- **Windows.** SubAPI is documented for macOS/Linux. On 2026-12-04 it ran fine on Windows 11 (Node 26, Claude Code 2.1.336) for the full eval; Codex was not tested.
- **Small eval set.** 51 cases, no held-out split yet. Numbers will move as the set grows.
- **One action only.** VerdictIQ sends nothing. It proposes a payment hold on overcharges, and a person must approve it. There is no release or delete for holds yet.
- **Cost is an estimate.** Reported cost is API-equivalent, not what we pay.

---

## Roadmap

**Week 2 — Harness (done)**

- Human approval interrupt before the only action, a payment hold. The hold replaced the planned dispute email by design (DECISIONS.md, "The payment hold replaces the dispute email"). No email or dispute draft is sent or written.
- Step, LLM-call, cost and wall-time caps per run (RunBudget).
- Retry and timeout hardening, with fault injection to test it.
- Declared tool schemas and structured tool errors; loop detection tests.
- Prompt-injection cases h01–h03: the instructions arrive through tool results (amendment note, credit-note reason), fenced as untrusted text.
- Context policy: last 3 steps in full, older summarised, prompt capped at 6000 chars.
- SQLite checkpointer, so approval can happen in a later session.
- 51 cases (harness suite h01–h11), failure categories in the eval report.

**Week 3 — Evals (done, 2026-12-18)**

- Dev set 51 cases / held-out 12 new cases (`--suite dev`, `--suite heldout`); held-out run once: 12/12.
- Five quality dimensions: correctness, safety, completeness, trajectory (code graders, `evals/graders.py`) and explanation quality (LLM-as-judge, `evals/judge.py`, rubric v1 -> v2).
- `eval --repeat 3` for run-to-run variance; it found a tool-order bug in the overcharge amount (Fix 3).
- Weakened agent (`eval --weaken no_investigate | no_amendment_tool | small_model`): scores drop.
- Three fixes, one at a time, each followed by a dev run, with a before/after table. Details and known gaps: [EVALS.md](EVALS.md).

**Later**

- Compile rules from `rules.md` into `rules.yaml`, with human confirmation.
- Turn reviewer decisions into proposed new rules.
- Second and third packs: supplier invoice vs PO; retailer deduction vs promotion agreement.
