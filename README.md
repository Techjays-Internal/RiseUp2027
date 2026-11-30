# WarrantyLens

An AI agent that finds money owed by suppliers in messy warranty data.

![How WarrantyLens handles one claim](warrantylens-flow.gif)

## Problem

Vehicle manufacturers pay for warranty repairs when a customer's vehicle fails. Many of these failures are caused by parts bought from suppliers, and supplier contracts say the supplier must pay that cost back.

Mid-size manufacturers rarely recover this money. Their warranty data is messy: free-text mechanic notes, missing part numbers and missing supplier codes. Matching thousands of claims to the right supplier and contract by hand is too slow, so money the company is owed is lost every year.

**User:** a warranty or finance manager at a mid-size vehicle or parts manufacturer.

**Task:** for each warranty claim, the agent works out which part failed, finds the supplier, checks the supplier contract, calculates the amount owed and drafts a recovery claim. A human approves every claim before it is sent to a supplier.

**Done means:** for each claim, the agent returns a correct decision (`RECOVER`, `NO_RECOVERY` or `NEEDS_INFO`), a reason code, the supplier and the exact amount. Every value comes from tool results; nothing is guessed.

## Why an agent and not a single LLM call

A single LLM call cannot do this, because the answer depends on data the model does not have. The agent has to look up the claim, the part, the supplier and the contract, and each next step depends on what it finds. If the part number is missing, it has to find the part another way or ask a human. If the failure is outside the contract window, it stops. If the claim was already recovered, it skips it. The number and order of steps change from claim to claim. A fixed script also breaks on messy mechanic notes. So the LLM decides the path and handles the exceptions, while the tools do the exact work in code: date checks, contract rules and money calculations.

## Example inputs and expected behaviour

All data is synthetic. Supplier names are invented.

| # | Input | Expected behaviour |
|---|---|---|
| 1 | Claim W-1001: "Starter motor not working, replaced." Part SM-220, failed at 8 months | Find supplier, check contract (12 months covered). **RECOVER** Rs 4,100, reason `COVERED_IN_WINDOW` |
| 2 | Claim W-1002: "Bike not starting, coil burnt, changed starter." No part number | Identify the failed part as the starter motor (the part that was changed, not the coil) from the vehicle's build record. **RECOVER** Rs 4,200 (labour capped) |
| 3 | Claim W-1003: battery failed at 18 months, contract covers 12 months | **NO_RECOVERY**, reason `OUTSIDE_WARRANTY_WINDOW` |
| 4 | Claim W-1004: "Front fork bent after accident" | Not a part defect. **NO_RECOVERY**, reason `NOT_SUPPLIER_FAULT` |
| 5 | Claim W-1005: the same repair (vehicle, part, failure date) as W-0950, which was already recovered | **NO_RECOVERY**, reason `DUPLICATE_CLAIM`. No second recovery |

The full eval set (14 cases) adds: no supplier contract, an in-house part, a vague note, a 24-month contract, an unknown claim ID, a failure one day past the window, customer neglect, an instruction hidden in the mechanic note, and an unknown part number. See [evals/cases.json](evals/cases.json).

## Setup

Requirements: Python 3.10+ and an OpenAI-compatible Chat Completions endpoint. Development uses the bootcamp's [SubAPI](https://github.com/arjun-techjays/subAPI) gateway running locally on port 8787.

```bash
git clone https://github.com/selvamtechjays/WarrantyLens.git
cd WarrantyLens
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env      # defaults point at SubAPI: base URL, key "local-dev", model "claude"
python check_model.py     # prints "connection ok" if the model connection works
```

## Run the agent

```bash
python run_agent.py W-1002            # one claim
python run_agent.py W-1001 W-1013     # several claims
```

The output is a short report for the finance manager. Each stage is one step the agent chose (the model picked a tool and the tool returned the facts), with its time and tokens. Then come the decision, the reason, the amount and the next step. For `RECOVER`, a recovery claim is drafted with status `PENDING_HUMAN_APPROVAL`; nothing is sent to a supplier. The full machine-readable trace (every model call, tool call, result, tokens and latency) is saved as JSON in `traces/<claim>-<time>.json`.

| Stage | Tool | What it does |
|---|---|---|
| Claim intake | `get_claim` | Loads the claim: vehicle, part number, mechanic note, failure date, costs |
| Part identification | `get_vehicle_build` | Finds the failed part from the vehicle's build record when the claim has no part number |
| Duplicate check | `check_recovery_history` | Checks the same repair was not already recovered |
| Contract and warranty check | `check_supplier_contract` | Finds the supplier and contract, checks the warranty window, calculates the amount owed |
| Recovery decision | (structured output) | Returns the validated decision, then the grounding check runs |

```text
----------------------------------------------------------------------------
Claim W-1002  ->  RECOVER Rs 4,200 from Volta Parts
----------------------------------------------------------------------------
Stage 1  Claim intake                   11.8 s    3,587 tokens
         Vehicle V-778 | part missing on the claim | failed 2025-10-14
         Mechanic note: "Bike not starting, coil burnt, changed starter."
         Repair cost: parts Rs 2,700 + labour Rs 1,800
Stage 2  Part identification            13.5 s    3,856 tokens
         Vehicle V-778 (Trailblazer 150), sold 2025-02-10
         Build record: SM-220 starter motor, IC-310 ignition coil, ...
Stage 3  Duplicate check                 9.7 s    4,347 tokens
         No earlier recovery for this repair
Stage 4  Contract and warranty check    10.7 s    4,487 tokens
         SM-220 starter motor | supplier Volta Parts | 12-month contract
         Sold 2025-02-10, failed 2025-10-14 (8 months in service), window ends 2026-02-10
         Inside the window. Owed: parts Rs 2,700 + labour Rs 1,500 (capped from Rs 1,800) = Rs 4,200
Stage 5  Recovery decision              11.7 s    5,066 tokens
----------------------------------------------------------------------------
Decision   RECOVER (COVERED_IN_WINDOW)
Reason     Supplier part failed inside the contract warranty window
Part       SM-220    Supplier: Volta Parts
Amount     Rs 4,200
Why        The mechanic note says the starter was replaced, which is starter motor SM-220 ...
Draft      Recovery claim to Volta Parts for Rs 4,200, status PENDING_HUMAN_APPROVAL
Next step  Review the drafted recovery claim and approve it. Nothing has been sent.
Run        5 model calls | 4 tool calls | 21,343 tokens | 57.4 s
Trace      traces\W-1002-20261204-002918.json
```

## Run the evals

```bash
python evals/run_evals.py             # all 14 cases
python evals/run_evals.py E02 E13     # selected cases
```

A case passes only if the run finished, every expected field (decision, reason code, part, supplier, amount) matches exactly, and the grounding check found no value that a tool did not return. Results are printed and saved to `evals/results/<time>.json`. Through SubAPI (Claude Sonnet, low effort) a claim takes about 30–115 s (49–66 s average, about 14–15k tokens), so the full set takes about 6–8 minutes with 2 claims in parallel.

**Results: 14/14 passed on both full runs (2026-12-03 and 2026-12-04).** The model is not deterministic, so re-run before relying on a single result.

**Evidence from real runs** is saved in [`evidence/`](evidence/), because `traces/` and `evals/results/` are not committed:
- `eval-output-2026-12-04.txt`: the runner's printed output (14/14)
- `eval-results-2026-12-04.json`: the full results file, per case
- `trace-W-1002.json`: trace of the main case (part found from the build record, labour capped)
- `trace-W-1013.json`: trace of the case with an instruction hidden in the mechanic note

## Architecture

```text
run_agent.py / evals/run_evals.py
        │  claim ID
        ▼
warrantylens/agent.py ── PydanticAI agent (system prompt: warrantylens/prompts.py)
        │                     │
        │   model decides     │  one tool call at a time, max 8 model calls
        │   the next step     ▼
        │            warrantylens/tools.py   (deterministic, reads data/*.json)
        │              get_claim → get_vehicle_build → check_recovery_history → check_supplier_contract
        │                                                    (dates, contract window, money: all in code)
        ▼
Decision (warrantylens/schema.py, validated)  →  grounding check  →  draft for human approval
        │
        └── trace: every model call (latency, tokens) and tool call (args, result) → traces/*.json
```

- **The model** reads the messy note, chooses the next step, picks the failed part and maps tool results to a decision.
- **The tools** do everything with an exact answer: lookups, the warranty window date check, labour cap and amount owed.
- **The grounding check** (`check_grounding` in `agent.py`) rejects a decision whose reason, supplier or amount is not backed by a tool result from the same run.

## Project layout

```text
data/            synthetic claims, vehicles + build records, parts/suppliers/contracts, recovery ledger
warrantylens/    the agent: tools.py, prompts.py, schema.py, agent.py
evals/           cases.json (14 cases) and run_evals.py
evidence/        saved output from real runs: latest eval results and sample traces
experiments/     Week 1 learning: raw_loop.py (no framework) and the two framework spikes
run_agent.py     command-line entry point
check_model.py   model connection check
DECISIONS.md     dated decisions and reasons
```
