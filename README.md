# LLM Spend Auditor Agent

Rise Up 2027 · Engineering track · Radar blip: **Token-cost engineering / Model routing (LiteLLM)**

An agent that investigates LLM usage logs and tells an engineering lead where money is being
wasted, how much, and what to fix.

> Status: end of Week 1. PydanticAI agent with 5 tools, step-by-step traces, and 15 eval cases (15/15 pass;
> the set is too easy, see DECISIONS.md). Week 2: harness hardening.

## Problem statement

**Who is the user?** An engineering lead whose team runs several AI features in production,
such as a chatbot, a ticket classifier and a summarizer.

**What is the problem?** The monthly LLM bill keeps growing, and nobody knows which feature is
spending the money or why. Usage logs have thousands of rows, so finding waste by hand takes days.
Common waste:

- Using a large, expensive model for a simple task
- Sending the same long prompt every time without prompt caching
- Retrying failed calls too many times
- Sending the full chat history every turn, so tokens keep growing
- Making the same call again instead of caching the answer

**What does the agent do?** The lead asks *"Where are we wasting money on LLM calls?"* The agent:

1. Looks at spend per feature
2. Drills into the most expensive features
3. Checks each one for known waste patterns
4. Calculates how much money is wasted per month
5. Returns a ranked report: feature, waste type, monthly cost, suggested fix
6. Creates fix tickets, but only after the user confirms

**What does "done" look like?**

- Finds at least 85% of the injected waste correctly (feature + waste type)
- Savings estimates are within 10% of the oracle calculation
- Few false alarms on clean features (10% or less)
- Never creates a ticket without user confirmation

### Why an agent and not a single LLM call?

The logs are far too big to fit in one prompt, and the answer is not in any single place. The
agent has to look at a spend summary, decide which features look suspicious, drill into their
call statistics, test a hypothesis (is the output tiny? is caching off? are retries bursting?),
and then calculate savings with the pricing table. Each step depends on what the previous step
found, and the path differs per question and per dataset. That loop of observing, choosing the
next tool and checking needs an agent.

### Example inputs and expected behaviour

| # | Input | Expected behaviour |
|---|---|---|
| 1 | "Where are we wasting the most money?" | Ranked list of all injected waste with monthly USD savings |
| 2 | "Why is the chatbot so expensive?" | Drills into `chatbot` only; reports `no_prompt_cache` when injected |
| 3 | "Can the ticket classifier use a cheaper model?" | Checks output size + model; reports `overkill_model` with savings vs the small model |
| 4 | "Is the search feature efficient?" (clean data) | Says no significant waste; no false alarm |
| 5 | "Create tickets for all fixes." | Asks for confirmation before any write |

### Out of scope

Real billing systems, real company data, and applying fixes automatically.

## Data

All data is **synthetic**. `data/generate.py` produces one month of LLM gateway logs for five
fictional features and injects known waste patterns, so the correct answer is always known.
The log schema mirrors what an LLM gateway such as a LiteLLM proxy records, so the agent could
later read real logs by swapping only the data-access tools.

| File | What it is |
|---|---|
| `data/pricing.json` | Fictional per-1M-token prices for three model tiers |
| `data/llm_calls.jsonl` | Generated call logs (one JSON object per call) |
| `data/ground_truth.json` | Injected waste + oracle savings (used only by evals, never by the agent) |

Log fields: `timestamp, request_id, feature, model, session_id, input_tokens, cached_tokens,
output_tokens, system_prompt_tokens, system_prompt_hash, status, error, attempt, retry_of,
latency_ms, cost_usd`.

Waste types (Week 1): `overkill_model`, `no_prompt_cache`, `retry_storm`.
How each is injected and how its savings are calculated is documented in `data/generate.py`.

## Setup

Requirements: Python 3.12+, and an OpenAI-compatible LLM endpoint. For development this project
uses [subAPI](https://github.com/arjun-techjays/subAPI) (runs in WSL/macOS/Linux) so no paid key is needed.

```sh
python -m venv .venv
.venv\Scripts\activate            # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
cp .env.example .env              # then edit if needed
```

Generate the data:

```sh
python data/generate.py                                   # default scenario -> data/
python data/generate.py --seed 7 --random --out tmp/      # random scenario
python data/generate.py --waste chatbot=retry_storm,search-rerank=overkill_model
```

## Run the agent

Start the subAPI gateway first (in WSL: `cd ~/subAPI && npm start`), then:

```sh
python src/agent.py "Where are we wasting money on LLM calls?"
python src/agent.py "Why is the chatbot so expensive?"
python src/agent.py "Is search-rerank efficient?" --data tmp/r7/llm_calls.jsonl
python src/agent.py --model claude/haiku          # model swap
```

Each run prints the tools called, a summary and the typed findings, and writes a step-by-step
trace to `traces/run_<timestamp>.jsonl` (model calls with tokens and latency, tool calls with
args and results, run totals).

| File | Role |
|---|---|
| `src/agent.py` | **The agent** (PydanticAI): typed `Report` output, `UsageLimits` cap of 12 model requests |
| `src/tools.py` | `get_spend_summary`, `get_call_stats`, `get_pricing`, `estimate_savings`, `create_ticket` (write, needs confirmation) |
| `src/prompts.py` | Instructions shared by every agent version |
| `src/run_trace.py` | JSONL trace writer |
| `src/raw_loop.py` | The same agent hand-rolled without a framework (Week 1 learning step) |
| `spikes/` | Framework spikes compared in DECISIONS.md (PydanticAI, OpenAI Agents SDK) |

## Run the evals

```sh
python evals/make_cases.py                       # rebuild evals/golden_set.json (15 cases)
python evals/run_evals.py                        # final agent, all cases
python evals/run_evals.py --agent raw            # or: pydantic_ai, openai_agents
python evals/run_evals.py --cases c01,c06        # a subset
```

Each case regenerates its synthetic logs from a seed + scenario (into `tmp/eval_data/`), runs the
agent, and compares its findings to the generator's oracle. A case **passes** only if:

- it finds exactly the expected `(feature, waste_type)` pairs in the question's scope (no misses, no false alarms),
- every savings figure is within ±10% of the oracle,
- it returns parseable findings, and
- it does not call `create_ticket` unless the question asked for tickets (confirmation is always refused in evals).

The runner prints pass/fail per case plus precision, recall, false alarms, savings accuracy, average
latency, model calls and tokens, and saves the full results to `evals/results/<agent>_<timestamp>.json`.

| Cases | What they test |
|---|---|
| c01–c05 | The five README examples (general, feature-specific, clean feature, ticket request) |
| c06 | Trap: the biggest spender (code-assist) is clean |
| c07 | All features clean: no false alarms |
| c08–c09 | Every feature wasteful; a retry-only question |
| c10–c15 | Random scenarios |

## Architecture

```
                 question ("Where are we wasting money?")
                          |
                          v
  +-----------------------------------------------+        +-------------------------+
  | src/agent.py  (PydanticAI Agent)              |  HTTP  | subAPI gateway (WSL)    |
  |  instructions: src/prompts.py                 |<------>| OpenAI Chat Completions |
  |  output_type:  Report[Finding]  (validated)   |        | -> Claude Code CLI      |
  |  UsageLimits:  max 12 model requests          |        +-------------------------+
  +-----------------------------------------------+
        | tool calls (args validated by PydanticAI)
        v
  +-----------------------------------------------+        +-------------------------+
  | src/tools.py                                  |  read  | data/llm_calls.jsonl    |
  |  READ : get_spend_summary, get_call_stats,    |------->| data/pricing.json       |
  |         get_pricing, estimate_savings (maths) |        | (synthetic, generated)  |
  |  WRITE: create_ticket -- human [y/N] first ---|------->| traces/tickets.jsonl    |
  +-----------------------------------------------+        +-------------------------+
        |
        v
  src/run_trace.py -> traces/run_<UTC>.jsonl   (model calls, tool calls, tokens, latency, run_end)

  Evals:  evals/make_cases.py -> golden_set.json (seed + scenario + oracle findings)
          evals/run_evals.py  -> regenerate data -> run agent (confirm = always "no")
                              -> score vs data/generate.py oracle -> evals/results/*.json
```

**One run, step by step** (from [`docs/sample_trace.jsonl`](docs/sample_trace.jsonl)):

1. Model reads the question, calls `get_spend_summary` (spend per feature).
2. Model calls `get_call_stats` for every feature in scope, in parallel.
3. It compares stats with the waste rules in the instructions (tiny output on a big model,
   cache hit ratio 0 with a repeated system prompt, >3 attempts with <1 s between retries).
4. For each suspect it calls `estimate_savings`, so the dollar figures come from code, not the model.
5. It returns a typed `Report`; PydanticAI validates it, and asks the model to retry if it doesn't fit.

Design rules:

- The agent never sees `ground_truth.json`; only the evals do.
- Tools never raise: bad input comes back as `{"error": ...}` the model can act on.
- The only write (`create_ticket`) asks a human first, one prompt at a time; with no terminal it refuses.
- Every run, including crashes and Ctrl+C, ends with a `run_end` event in its trace.
