# InsightPilot: "Ask your data, skip the dashboard request"

Rise Up 2027 · Engineering track · Nikitha · POC: Shun, Arjun

## The problem
Business users (sales heads, PMs, finance) have questions that aren't on any existing dashboard:
*"Which category dropped most last quarter, and where?"* Today that becomes a request to the BI
team: model the data, write DAX, build a visual, publish. That takes **days**, for a question
that is often asked once.

**InsightPilot** answers those questions **directly from the source tables that normally feed
Power BI**. A user asks in plain English and gets back:

1. the **number(s)**,
2. a **short explanation** (what was included and excluded, and how the metric is defined),
3. the **SQL it ran**, so a BI developer can verify it,
4. a **suggested visual** in case the question turns into a recurring report.

It **replaces the ad-hoc report request**. Monitoring dashboards that people check every day stay.

**Who it's for:** non-technical business users. **Done looks like:** the answer matches what a BI
developer would compute by hand, follows the business definitions, and never changes data.

## Why an agent and not a single LLM call
A single LLM call can't see the data. It would have to guess table names, guess how "revenue" is
defined, and make up numbers. To answer correctly, the system has to **act in steps and react to
what it finds**:
1. discover which source tables exist and how they join,
2. look up the business definition of the metric (e.g. Net Revenue excludes cancelled orders and
   subtracts discounts and returns),
3. write SQL and run it,
4. read the result or the error, then fix and retry (wrong column, double-counting join),
5. sometimes drill down further ("…and which category drove the drop?").

The number of steps depends on the question and on what each step returns. That is what makes it an agent.

## Example questions and expected behaviour
"Today" in this dataset is 2026-12-01. Correct answers were computed by hand from the synthetic data.

| # | Question | Expected behaviour |
|---|---|---|
| 1 | What was net revenue by region last quarter? | Treats "last quarter" as Q3 2026; uses the glossary's Net Revenue; excludes cancelled orders. **East 9,107,847.97 · South 8,681,382.20 · North 7,886,870.67 · West 5,486,992.41 INR.** (Including cancelled orders would wrongly give 32.8M total instead of 31.16M.) |
| 2 | Which category and region dropped the most from Q2 to Q3 2026? | Compares Q2 vs Q3 2026 by category × region. Should notice "most" is ambiguous: **by amount** it's Electronics–East (−2.42M); **by %** it's Furniture–West (2.98M → 0.97M, −67%). Good answers mention both. |
| 3 | What was the average order value by channel in November 2026? | Uses DISTINCT order count. **Online 11,091.37 · Partner 10,890.19 · Store 10,651.62 INR.** (Forgetting DISTINCT gives about 6,000, a classic double-count.) |
| 4 | Which category had the best gross margin in 2026? | **Office Supplies, 33.43%** (then Furniture 32.79%, Apparel 32.44%, Electronics 31.25%). |
| 5 | What was our return on marketing spend last month? | **Declines politely:** there is no marketing spend data in these sources. Must not invent a number. |

## Data (synthetic only, no customer data)
`data/generate.py` creates fake but realistic source-system exports (seeded, so identical every run):

| Table | Like a… | Rows |
|---|---|---|
| `customers` | CRM export | 1,200 |
| `products` | product master | 32 |
| `orders` | sales order headers | 19,697 |
| `order_items` | sales order lines | 34,287 |
| `returns` | refunds system | 1,338 |

Deliberate real-world traps: cancelled orders, line-level discount amounts, returns in a separate
table, and one planted story (a West Furniture slump in Q3 2026).

**Business glossary:** `model/metrics.yaml` holds metric definitions, business rules, table and
column descriptions, joins and synonyms. It is the Power BI semantic model rewritten for an AI.

## Setup
Requires Python 3.11+, plus [subAPI](https://github.com/arjun-techjays/subAPI) for model access
(no paid API key needed; it uses a signed-in Claude CLI). On Windows, subAPI runs in WSL.
```
pip install -r requirements.txt
python data/generate.py          # builds data/sales.duckdb
copy .env.example .env           # defaults point at subAPI on 127.0.0.1:8787
```
**Before running the agent or evals, start subAPI** in a WSL/Ubuntu terminal and leave it open:
```
cd ~/subAPI && npm start
```

## How to run
```
python agent/tools.py            # self-test of the 4 tools (no AI needed)
python agent/llm.py              # checks the connection to Claude via subAPI
python agent/app.py "What was net revenue by region last quarter?"        # the agent (Pydantic AI)
python agent/raw_loop.py "What was net revenue by region last quarter?"   # hand-written version, for comparison
```
Each run prints the steps and the answer, and writes a step-by-step trace to `traces/`.
```
python agent/show_trace.py           # the latest run as a timeline: each Claude call, tool call, tokens, seconds
```
Three saved example runs are in `examples/sample_runs/` (a normal answer, the agent fixing its
own mistake, and refusing to delete data). View one with
`python agent/show_trace.py examples/sample_runs/02_gross_margin_self_corrects.jsonl`.

**Evals** (golden set of 14 questions with answers computed from the data):
```
python evals/build_golden.py          # (re)builds evals/golden.jsonl, the answer key
python evals/run_evals.py             # asks the agent every question, prints PASS/FAIL + score
python evals/run_evals.py --agent raw # same, for the hand-written loop
python evals/show_results.py          # re-print the latest saved report (no model calls)
```
Results are saved to `evals/results/`.

## Architecture (Week 1, so far)
```
 user question
      │
      ▼
 ┌──────────────┐   tool call   ┌──────────────────────────────┐
 │  LLM (Claude) │ ───────────▶ │ tools.py                     │
 │ Pydantic AI   │ ◀─────────── │  list_tables / describe_table│──▶ data/sales.duckdb (read-only)
 └──────────────┘  tool result  │  get_metric_definitions      │──▶ model/metrics.yaml
      │                         │  run_sql (SELECT only)       │
      ▼                         └──────────────────────────────┘
 answer + SQL + explanation + suggested visual      (every step → traces/*.jsonl)
```

## Repo map
| Path | What |
|---|---|
| `data/generate.py` | synthetic source data → `data/sales.duckdb` |
| `model/metrics.yaml` | business glossary |
| `agent/tools.py` | the 4 tools and their schemas |
| `agent/app.py` | **the agent**, built with Pydantic AI |
| `agent/raw_loop.py` | the same agent with a hand-written loop (Week 1 learning) |
| `agent/llm.py`, `agent/trace.py` | model connection check; JSONL trace per run |
| `agent/show_trace.py` | prints a trace as a readable timeline |
| `examples/sample_runs/` | 3 saved traces kept as evidence (`traces/` itself is not committed) |
| `evals/` | golden set builder, answer key, eval runner, saved results |
| `spikes/` | framework spike code (Pydantic AI); see DECISIONS #8 |
| `DECISIONS.md` | dated decisions and reasons |
| `writeups/` | Saturday write-up drafts |
