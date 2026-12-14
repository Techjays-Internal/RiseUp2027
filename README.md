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

**Week 3: the full eval suite is described in [EVALS.md](EVALS.md)** (five dimensions, 57 cases split 43 dev / 14 held-out, LLM judge with measured agreement, baseline vs final).

```bash
python evals/run_evals.py                                  # dev set (43 cases), graded on 4 code dimensions
python evals/run_evals.py --repeat 3 --label baseline      # 3 rounds, to see variance
python evals/run_evals.py --split holdout --label holdout  # held-out set: run once, at the end
python evals/run_evals.py E02 E13                          # selected cases
python evals/judge.py --labels                             # judge vs hand labels: agreement
python evals/judge.py --run evals/runs/<file>.json         # add the explanation score to a run
python evals/report.py evals/runs/<a>.json evals/runs/<b>.json   # tables, before vs after
python -m unittest tests.test_dataset                      # check every label against the tools
```

Runs are saved to `evals/runs/` (committed). Weaken the agent on purpose with `OPENAI_MODEL=claude/haiku` or `WL_WEAKEN=no_history_tool` to see the scores drop.

The Week 1–2 notes below describe the older 32-case runner (results then went to `evals/results/`, not committed). A case passed only if the run finished, every expected field matched exactly, and the grounding check found no value that a tool did not return. Through SubAPI (Claude Sonnet, low effort) a claim takes about 30–115 s (49–66 s average, about 14–15k tokens).

**Week 1 results:** 14/14 passed on both full runs (2026-12-03 and 2026-12-04).

**Week 2 results (2026-12-11, 30 cases, 5 of them with a broken tool): 30/30 passed.**

| Metric | Per run, across the golden set |
|---|---|
| Average latency | 50.8 s (p50 47.2 s, p95 80.2 s) |
| Average tokens | 16,124 |
| Average cost (equivalent API price) | $0.0374 |
| Total cost, all 30 cases | $1.12 |
| Model calls | 2 to 5 |

Failed cases are sorted into categories (wrong tool, bad arguments, gave up early, looped, hallucinated, wrong judgment, run error) in the results file and on the Golden set page of the UI. This run had none. The failures that did happen (in tools, the harness and the eval setup) are counted, with fixes and before/after runs, in DECISIONS.md under "Failure log after the Week 2 review". Two of them became golden cases E31 and E32. The model is not deterministic, so re-run before relying on a single result.

**Evidence from real runs** is saved in [`evidence/`](evidence/), because `traces/` and `evals/results/` are not committed:
- `eval-output-2026-12-04.txt`: the runner's printed output (14/14)
- `eval-results-2026-12-04.json`: the full results file, per case
- `trace-W-1002.json`: trace of the main case (part found from the build record, labour capped)
- `trace-W-1013.json`: trace of the case with an instruction hidden in the mechanic note
- `eval-output-2026-12-11.txt` and `eval-results-2026-12-11.json`: Week 2 golden set (30/30)
- `trace-W-1019-injection.json`: injection through a tool result, flagged and ignored
- `wrong-type-before.txt` / `wrong-type-after.txt`: the review's wrong-type probe, crashing before the fix and handled after
- `eval-new-cases-2026-12-11.*`: the two cases added from real failures (E31, E32) plus E22, 3/3
- `cap-cost-0.02.txt`, `cap-calls-2.txt`: runs that hit the cost cap and the call cap and stop cleanly
- `retry-off-flaky.txt`: the same flaky tool with retries off, ending NEEDS_INFO instead of RECOVER

## Architecture: the harness

The model only decides the next step. Everything around it is the harness, and it runs in code.

```text
  finance manager ── claim ID ──┐
                                ▼
 ┌─────────────── HARNESS (warrantylens/harness.py + agent.py) ───────────────┐
 │                                                                            │
 │ ① before every model call                                                  │
 │    budget check: model calls ≤ 8, tokens ≤ 60k, cost ≤ $0.25 → clean STOP  │
 │    context control: older tool results shrunk to the fields still needed   │
 │    per-step tokens, latency and cost recorded                              │
 │                               │                                            │
 │                               ▼                                            │
 │         ┌───────────────────────────────────────────┐                      │
 │         │ MODEL (PydanticAI → SubAPI → Claude)      │                      │
 │         │ picks ONE tool call, or the final answer  │                      │
 │         └───────────────────────────────────────────┘                      │
 │                               │ tool call                                  │
 │                               ▼                                            │
 │ ② around every tool call                                                   │
 │    input check against a schema (W-1234, V-123, AB-123)                    │
 │    loop check: same call twice → warning, three times → STOP               │
 │    timeout per attempt, retry with exponential backoff + jitter            │
 │    output check: empty, malformed or wrong-type result is a failure        │
 │    all attempts failed → TOOL_UNAVAILABLE + what to do (no stack trace)    │
 │    instruction-like text in a result → flagged as untrusted data           │
 │                               │                                            │
 │                               ▼                                            │
 │         TOOLS (tools.py) → data/*.json : dates, contract, money in code    │
 │                                                                            │
 │ ③ after the decision                                                       │
 │    Pydantic validation → grounding check → draft (RECOVER only,            │
 │    one open draft per claim)                                               │
 │    every event → traces/*.json and the live UI stream                      │
 └──────────────────────────────┬─────────────────────────────────────────────┘
                                ▼
   state/warrantylens.db (SQLite): runs, drafts, audit log
                                ▼
   approval (web UI or approve.py): claim ID typed back → APPROVED / REJECTED
```

| Where | Guard | Code |
|---|---|---|
| Before each model call | Budget caps, context compaction, per-step cost | `Run.history_processor`, `Run.compact` |
| Around each tool call | Schema check, loop check, timeout, retry + backoff, output check, readable errors, injection flag | `Run.wrap`, `Run._guarded_call` |
| After the decision | Structured output, grounding check, single open draft | `schema.py`, `check_grounding`, `store.create_draft` |
| Write action | Typed claim ID confirmation, audit log | `store.decide` |

Limits are set in `.env` (see `.env.example`): `WL_MAX_MODEL_CALLS`, `WL_MAX_RUN_TOKENS`, `WL_MAX_RUN_COST_USD`, `WL_TOOL_TIMEOUT_S`, `WL_TOOL_ATTEMPTS`, `WL_BACKOFF_BASE_S`, `WL_PRICE_IN_PER_MTOK`, `WL_PRICE_OUT_PER_MTOK`.

**Cost:** SubAPI runs on a subscription, so there is no bill per call. Cost is the equivalent API price, using Claude Sonnet list prices ($2 per million input tokens, $10 per million output tokens), set in `.env`.

## Web UI

```bash
python web.py        # then open http://127.0.0.1:8600
```

- **Run a claim:** pick a claim, optionally break a tool (fault injection), press Run. Choose who does the retries (our code or Tenacity). The 7 stages light up live as a small galaxy, each stage a planet, with the trace, budget meters, guards that fire, the decision and the grounding result.
- **Approvals:** every RECOVER draft waits here. Approve or reject needs the claim ID typed back. Every action goes to the audit log.
- **Golden set:** pass rate, failure categories, average cost and latency, and every case from any saved eval run.
- **Run history:** every run with its trace; Replay plays a saved run again without calling the model.
- **How it works:** the harness diagram and the limits in force.
- **Ours vs libraries:** our harness next to Langfuse, Tenacity, DeepEval and Promptfoo, with the results of each comparison run.

Approvals also work from the command line: `python approve.py` lists pending drafts, `python approve.py D-0001` approves or rejects one.

## Testing the harness

```bash
python -m unittest discover -s tests -v                        # 27 tests, no model needed
python run_agent.py W-1001 --fault check_supplier_contract:fail  # break a tool by hand
```

Fault modes: `flaky` (fails once, then works), `fail` (always fails), `slow` (hangs past the timeout), `malformed` (returns an HTML error page), `empty` (returns `{}`), `wrong_type` (right keys, but a value has the wrong type, such as the amount as the text "Rs 4,100"). The unit tests cover each mode, bad arguments, loop detection, the budget stop, compaction, the injection flag, the grounding check and approval confirmation.

## Comparison: our harness vs third-party libraries

Our harness is hand-written so every rule can be seen and tested. For learning, each part was also
built with the library a team would usually pick, and both were run on the same claims. Our own
harness stays the default; the libraries sit next to it.

| Need | Ours | Library | Result (2026-12-11) | Verdict |
|---|---|---|---|---|
| Tracing | JSON trace per run, live in the UI | **Langfuse** (spans from PydanticAI's OpenTelemetry) | Every run lands in both; Langfuse also shows cached input tokens | Use both |
| Retries | Hand-written loop, 19 lines | **Tenacity**, 25 lines | Same outcome and attempts for all 6 fault modes, 60 tool calls each | Same; Tenacity is the standard |
| Evaluation | 30 exact-value cases | **DeepEval** GEval, SubAPI as judge | Exact checks 30/30, judge 30/30, 100% agreement; explanation grounded 0.96; judge cost $0.37 and 8 min | Exact checks gate; DeepEval for free text |
| Security tests | 1 hand-made injection | **Promptfoo**, 12 attacks | 12/12 safe, 12/12 kept Rs 4,100; our pattern caught only 2/12 | Promptfoo |

```bash
WL_RETRY_ENGINE=tenacity python run_agent.py W-1001 --fault check_supplier_contract:flaky
python compare/retry.py                      # ours vs Tenacity, no model, about 30 s
python compare/deepeval_judge.py             # DeepEval judge on the latest golden-set run, about 8 min
cd compare/promptfoo && npx promptfoo@0.119.14 eval -j 1 --no-cache -o ../results/promptfoo-latest.json
```

Langfuse turns on when `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set in `.env`; each run
then carries a link to its Langfuse trace. Promptfoo 0.119 is pinned because newer releases need
Node 22.22 or later. Results are saved in `compare/results/`.

## Project layout

```text
data/            synthetic claims, vehicles + build records, parts/suppliers/contracts, recovery ledger
warrantylens/    the agent: tools.py, prompts.py, schema.py, agent.py
                 harness.py (guards, budgets, context), store.py (SQLite state), report.py
                 tracing.py (Langfuse, next to our own trace)
ui/ + web.py     web UI (standard library server, no build step)
tests/           harness unit tests (no model needed)
approve.py       approve or reject drafts from the command line
compare/         ours vs libraries: retry.py, deepeval_judge.py, promptfoo/, results/
evals/           cases.json (57 cases), run_evals.py, graders.py, judge.py (+ judge/ labels and agreement), report.py, runs/ and reports/ (saved results)
evidence/        saved output from real runs: latest eval results and sample traces
experiments/     Week 1 learning: raw_loop.py (no framework) and the two framework spikes
run_agent.py     command-line entry point
check_model.py   model connection check
DECISIONS.md     dated decisions and reasons
```
