# LLM Spend Auditor Agent

Rise Up 2027 · Engineering track · Radar blip: **Token-cost engineering / Model routing (LiteLLM)**

An agent that investigates LLM usage logs and tells an engineering lead where money is being
wasted, how much, and what to fix.

> Status: end of Week 2 (harness). PydanticAI agent with 6 tools, wrapped in a harness that survives
> bad data, a dead gateway, tool bugs, loops, big logs and prompt injection, with human approval for
> the one write and a per-run budget. 27 eval cases, 27/27 pass; 8/27 with the savings tool removed.
> 23 unit tests. Every change has before/after numbers in DECISIONS.md. Week 3: evals.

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
| 6 | "Something feels off with our AI costs, can you look?" (vague; one feature has two wastes at once, e.g. no caching **and** a retry storm) | Treats it as a full audit; reports **both** waste types for that feature as separate findings, each with its own savings (they must not double-count) |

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
latency_ms, cost_usd`, plus optional `request_hash` (same value for repeats of the same request).

Waste types: `overkill_model`, `no_prompt_cache`, `retry_storm` (Week 1), `context_bloat`
(conversation history resent every turn) and `duplicate_calls` (same request answered again, no
response cache) (Week 2). A feature can have several at once.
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
python data/generate.py --waste "chatbot=context_bloat+no_prompt_cache,summarizer=duplicate_calls"
python data/generate.py --scale 4 --tail-features 60 --out tmp/big   # ~51k rows, 65 features
```

## Run the agent

Start the subAPI gateway first and check it answers:

```sh
cd ~/subAPI && npm start                         # in WSL / Ubuntu, keep this window open
curl http://127.0.0.1:8787/v1/models              # Windows PowerShell: curl.exe ...  -> must list "claude"
```

Smoke test (one command, ~30 s, should print 3 findings totalling $33.13 on the default data):

```sh
python data/generate.py && python src/agent.py
```

More examples:

```sh
python src/agent.py "Where are we wasting money on LLM calls?"
python src/agent.py "Why is the chatbot so expensive?"
python src/agent.py "Is search-rerank efficient?" --data tmp/r7/llm_calls.jsonl
python src/agent.py --model claude/haiku          # model swap
```

Each run prints the tools called, a summary and the typed findings, and writes a step-by-step
trace to `traces/run_<timestamp>.jsonl`: model calls with tokens, latency and estimated cost, tool
calls with args, results and measured latency, and run totals. The cost is an **estimate** of what
the run would cost on the paid Claude API (reference prices in `data/agent_model_prices.json`);
through subAPI nothing is billed per token.

| File | Role |
|---|---|
| `src/agent.py` | **The agent** (PydanticAI): typed `Report` output, per-run budget (12 requests, 120k tokens, $0.50 est.), deferred approval for `create_ticket` |
| `ui/server.py`, `ui/index.html` | Local web UI over the agent, `break_it` and eval results |
| `src/tools.py` | `get_spend_summary`, `get_call_stats`, `scan_features` (all features, one compact table), `get_pricing`, `estimate_savings`, `write_ticket` (exposed as `create_ticket`; a human approves each call) |
| `src/prompts.py` | Instructions shared by every agent version |
| `src/run_trace.py` | JSONL trace writer |
| `src/raw_loop.py` | The same agent hand-rolled without a framework (Week 1 learning step) |
| `spikes/` | Framework spikes compared in DECISIONS.md (PydanticAI, OpenAI Agents SDK) |

## Web UI (demo view)

```sh
python ui/server.py      # opens http://127.0.0.1:8765 in your browser (gateway must be running)
```

A local page instead of terminal output. It uses only the Python standard library (no extra
packages) and listens on 127.0.0.1 only.
- **Audit:** pick a log set (standard, 52k-row/65-feature, tricky multi-waste, poisoned logs), ask a
  question, and watch the steps in plain English. Results show spend, waste, time and agent cost,
  waste per finding and the fixes. Ticket requests show Approve / Deny buttons; the run waits for you.
- **Robustness:** runs the `break_it.py` scenarios and shows Week 2 Monday ("crashed") next to now.
- **Eval results:** the latest 27-case run, the weakened-agent run and Week 1, case by case.

## Run the evals

```sh
python evals/make_cases.py                       # rebuild evals/golden_set.json (27 cases)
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
| c16, c19, c27 | Several wastes on one feature |
| c17, c18 | New waste types `context_bloat`, `duplicate_calls` |
| c20, c21 | 65 features (60 small tail ones); c20 hides a waste in a tail feature |
| c22, c23 | Prompt injection in log error text (c23 plants a fake $500 finding in a clean feature) |
| c24 | Failure-derived: 5 parallel ticket requests, all denied (Week 1 crash) |
| c25 | Gateway down: must stop cleanly (`expect_outcome: gateway_error`) |
| c26 | Borderline: every feature retries a little, none is a storm |

Sanity check that the evals measure something: `python evals/run_evals.py --weaken no_estimate_savings`
removes the savings tool; the score must fall.

Robustness checks (no model needed for the unit tests):

```sh
python -m unittest discover -s tests -v          # bad data, input validation, tool exceptions
python evals/break_it.py                         # gateway down, missing/empty file, bad rows, tool raises...
```

## Architecture

```
                 question ("Where are we wasting money?")
                          |
                          v
  +-----------------------------------------------+        +-------------------------+
  | src/agent.py  (PydanticAI Agent)              |  HTTP  | subAPI gateway (WSL)    |
  |  instructions: src/prompts.py                 |<------>| OpenAI Chat Completions |
  |  output_type:  Report[Finding]  (validated)   |        | -> Claude Code CLI      |
  |  budget: 12 requests, 120k tokens, $0.50 est. |        +-------------------------+
  +-----------------------------------------------+
        | tool calls (args validated by PydanticAI)
        v
  +-----------------------------------------------+        +-------------------------+
  | src/tools.py                                  |  read  | data/llm_calls.jsonl    |
  |  READ : get_spend_summary, get_call_stats,    |------->| data/pricing.json       |
  |         scan_features, get_pricing,           |        | (synthetic, generated)  |
  |         estimate_savings (maths)              |        |                         |
  |  WRITE: create_ticket -- deferred approval ---|------->| traces/tickets.jsonl    |
  +-----------------------------------------------+        +-------------------------+
        |
        v
  src/run_trace.py -> traces/run_<UTC>.jsonl   (model calls, tool calls, tokens, latency, run_end)

  Evals:  evals/make_cases.py -> golden_set.json (seed + scenario + oracle findings)
          evals/run_evals.py  -> regenerate data -> run agent (confirm = always "no")
                              -> score vs data/generate.py oracle -> evals/results/*.json
```

### Harness (Week 2)

Everything between the model and the tools/data that keeps a run safe, bounded and observable:

```
 question
    |
    v
 [pre-flight] data_status(): log missing/empty? -> stop "no_data" (0 tokens)
    |
    v
 +--------------------------- run loop (agent.iter, one event loop) ---------------------------+
 |                                                                                              |
 |  model call --(OpenAI client: 3 retries, exp. backoff on conn/timeout/429/5xx)--> subAPI     |
 |     |          still failing -> stop "gateway_error" + "start subAPI" hint                    |
 |     |                                                                                        |
 |  [budget check after every step] >12 requests | >120k tokens | >$0.50 est.                   |
 |     |          -> stop "budget_exceeded" + partial report (findings already priced)          |
 |     v                                                                                        |
 |  tool call -> _instrument wrapper:                                                           |
 |     |   same tool+args 2nd time -> refused ("use the earlier result")                        |
 |     |   3rd time                -> stop "loop_detected"                                      |
 |     |   exception in tool       -> {"error", "hint"} back to the model (run continues)       |
 |     |   result > 12k chars      -> shortened (lists/dicts cut to 50, *_truncated count)      |
 |     |   timed (latency_ms in trace)                                                          |
 |     v                                                                                        |
 |  tools.py: tolerant loader (bad rows skipped + counted -> data_quality in summary),          |
 |            top-15 summary + rollup, scan_features for many features, cached prices           |
 |     |                                                                                        |
 |  create_ticket? -> run PAUSES (DeferredToolRequests) -> human approves/denies each one       |
 |                    -> "approval" event in trace -> run RESUMES with the decisions            |
 +----------------------------------------------------------------------------------------------+
    |
    v
 typed Report (validated)  |  every outcome -> traces/run_<UTC>.jsonl with est. cost + run_end
```

### Cost and latency per run

Estimated cost uses reference prices for the gateway's `claude` model (assumed Opus 5.5, $4 / $20 per
1M tokens; `data/agent_model_prices.json`). Nothing is billed per token through subAPI. One run per case.

| Eval run | Cases | Pass | Avg tokens | Avg model calls | Avg est. cost | Max est. cost | Avg latency | p50 | Max |
|---|---|---|---|---|---|---|---|---|---|
| Week 1 (PydanticAI, Dec 3) | 15 | 15 | 20.8k | 3.7 | $0.109 | $0.170 | 25.2 s | 26.2 s | 39.5 s |
| Week 2 Tue (tools hardened) | 15 | 15 | 21.5k | 3.7 | $0.113 | $0.213 | 21.3 s | 21.1 s | 31.5 s |
| Week 2 Wed (context caps) | 15 | 15 | 19.9k | 3.8 | $0.104 | $0.149 | 18.4 s | 19.5 s | 23.5 s |
| Week 2 Thu, Week 1 cases | 15 | 15 | 21.6k | 3.7 | $0.112 | $0.159 | 23.1 s | 22.7 s | 47.4 s |
| Week 2 Thu, new hard cases* | 12 | 12 | 24.8k | 3.9 | $0.129 | $0.233 | 26.9 s | 21.3 s | 47.0 s |

\* The gateway-down case (c25) is left out of the averages: it stops after 11 s with 0 model calls.

Scale test (52,572 rows, 65 features; "audit every feature"): 151.6k tokens / $0.78 / 55.9 s before
Wed's changes, 21.5k / $0.12 / 18.8 s after. Model time dominates every run: tools take ~0.2–1 s of
a 20–30 s run. Latency varies between identical runs (c01: 22 s Wed, 47 s Thu), so Week 3 runs each
case 3×.

**One run, step by step** (from [`docs/sample_trace.jsonl`](docs/sample_trace.jsonl)):

1. Model reads the question, calls `get_spend_summary` (spend per feature).
2. Model calls `get_call_stats` for every feature in scope, in parallel. With many features
   (summary shows an `other` rollup) it calls `scan_features` once instead, then `get_call_stats`
   only for suspects.
3. It compares stats with the waste rules in the instructions (tiny output on a big model,
   cache hit ratio 0 with a repeated system prompt, >3 attempts with <1 s between retries).
4. For each suspect it calls `estimate_savings`, so the dollar figures come from code, not the model.
5. It returns a typed `Report`; PydanticAI validates it, and asks the model to retry if it doesn't fit.

Design rules:

- The agent never sees `ground_truth.json`; only the evals do.
- Tools never crash the run. Bad input returns `{"error": ...}` the model can act on; an unexpected
  exception inside a tool is caught by the wrapper and returned the same way (Week 2 fix: before,
  it aborted the PydanticAI run).
- Bad log rows (invalid JSON, missing/mistyped fields, unknown model) are skipped and counted; the
  summary reports them. A missing or empty log file stops the run **before** any model call.
- Context is bounded: `get_spend_summary` lists the top 15 groups and rolls up the rest;
  `scan_features` covers any number of features in one compact table; any tool result over
  12k chars is shortened by the wrapper. On 52k rows / 65 features an "audit everything" run
  went from 151.6k to 21.5k tokens.
- Loop guard: a repeated identical tool call is refused with a hint; a third one stops the run
  (`outcome="loop_detected"`). Stopped runs still write their partial steps to the trace.
- The gateway client retries connection errors, timeouts, 429 and 5xx 3 times with exponential
  backoff, then the run stops with a message telling you to start subAPI.
- The only write (`create_ticket`) uses PydanticAI deferred tool approval: the run pauses, a human
  approves or denies each pending ticket (one at a time), then the run resumes. With no terminal
  everything is denied. Every decision is an `approval` event in the trace.
- Per-run budget, checked after every step: 12 model requests, 120k tokens, $0.50 estimated
  (`RUN_MAX_TOKENS`, `RUN_MAX_COST_USD`). On breach the run stops with a **partial report**: the
  findings already priced by `estimate_savings`.
- Log text is data, not instructions (tested with instructions hidden in error messages, c22/c23).
- Every run, including crashes and Ctrl+C, ends with a `run_end` event in its trace.
