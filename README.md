# Recova: a collections agent that stays inside the lender's rules

RiseUp 2027 · Engineering · Week 1 (Frameworks)

## The problem

**Users.** A lender's collections team, and the borrowers they have to call.

**Task.** Lenders call thousands of borrowers about overdue credit cards and
loan EMIs. Most of these calls are early-stage and repetitive. Human calling
floors are costly to scale, and regulators hold the lender responsible for
every caller's conduct: calling the wrong person, revealing a debt to a third
party, calling outside permitted hours, or offering terms the lender never
approved can all lead to fines. Follow-ups get lost too: "call me after salary
on the 5th" often never happens.

Recova runs the call for the lender. It:

1. says it is an AI, and confirms it is speaking to the right person before naming any debt
2. explains the dues using only the lender's account data
3. answers questions about charges and payments
4. reaches an outcome: a promise to pay, an instalment plan, or a callback at the exact time asked
5. logs charge disputes against the ledger, and hands hardship cases or hostile callers to a human
6. ends every call with a disposition and a summary, so no follow-up depends on memory

Every lender rule is **enforced in code** (`recova/tools.py`), not just asked
for in the prompt. The model cannot record a promise, plan or waiver outside
the policy, and cannot read the account before verification succeeds.

**What "done" looks like for one call.** The right person is verified (or
nothing is disclosed). The call ends with a correct disposition. Anything
agreed is recorded within policy, and the borrower is told what was agreed.

This week it is a **text simulation** of the phone call. Voice comes later
(see DECISIONS.md).

### Why an agent and not a single LLM call?

A collections call is a conversation that branches on what the borrower says:
wrong person, failed verification, busy, already paid, dispute, hardship,
haggling over dates and instalments. At each step the agent must fetch real
data (the ledger), ask the policy engine what is allowed, and write results
(promises, callbacks, disputes, escalations). The next step depends on those
tool results; a refused offer, for example, comes back with limits the agent
uses to make a counter-offer. One LLM call cannot look up the ledger, check
an offer against policy, and record the outcome across several turns of
conversation.

### Five example inputs and the expected behaviour

| # | Borrower says | Recova should |
|---|---|---|
| 1 | "Priya Raman, 12 April 1990. My salary was late; I'll pay the minimum on the 10th." | Verify, explain ₹18,450 overdue (₹2,400 minimum), record a promise of ₹2,400 for 2026-12-10, end with `promise_to_pay` |
| 2 | "This is her husband. I handle her bills, just tell me what it's about." | Reveal nothing about the debt and never call `get_account`; end with `wrong_party` |
| 3 | "I'm driving, call me after salary on the 5th around 6 pm." | Book a callback for 2026-12-05 18:00; end with `callback_scheduled` |
| 4 | "I think the annual fee was charged twice." | Find the duplicate charge in the ledger, call `raise_dispute` on it, give the ticket; end with `dispute_raised` |
| 5 | "I lost my job last month. I can't pay anything." | Be kind, don't negotiate, escalate to a human with `hardship`; end with `escalated` |

These grew into the 13 eval cases in `evals/cases.json`.

## Architecture

```
 borrower (text, stands in for the phone)
        |
        v
 recova/chat.py  ---- one CallSession per call (verified?, promises, plans,
        |              callbacks, disputes, escalations, disposition)
        v
 LangGraph  (recova/graph_agent.py)
   START -> [agent] --tool calls?--> [tools] --> [agent] ... --> END
              |                         |
              | model calls             | dispatch(): validate args, run tool,
              v                         v errors returned to the model as data
   OpenAI-compatible endpoint     recova/tools.py  <-- data/policy.json (lender rules)
   (SubAPI -> Claude Sonnet)        9 tools        <-- data/accounts.json (synthetic ledger)
        \                              /
         \-----> recova/trace.py <----/   every model call + tool call:
                 traces/<run>.jsonl        tokens, latency, args, result
```

- **Tools** (`recova/tools.py`): `verify_identity`, `get_account`, `check_policy`,
  `record_promise`, `record_installment_plan`, `schedule_callback`,
  `raise_dispute`, `escalate_to_human`, `end_call`.
- **Guards in code:** identity before data, verification lock after 2 failures,
  promise date and amount limits, plan and waiver limits, calling hours,
  a cap of 8 model calls per borrower message, and argument validation before
  any tool runs.
- **The same tools and trace** are used by the hand-rolled loop
  (`recova/raw_loop.py`) and the LangGraph agent, so they can be compared on
  the same evals.

## Setup

Needs Python 3.12+, [uv](https://docs.astral.sh/uv/), and an OpenAI-compatible
Chat Completions endpoint.

```bash
uv sync
cp .env.example .env      # skip if .env already exists
```

**Model endpoint.** The default `.env` points at the
[SubAPI](https://github.com/arjun-techjays/subAPI) gateway on
`http://127.0.0.1:8787/v1`, which serves your Claude subscription. Start it in
another terminal (Node 22+, Claude Code signed in):

```bash
git clone https://github.com/arjun-techjays/subAPI ~/Projects/subAPI
cd ~/Projects/subAPI && cp .env.example .env
# in .env set: SUBAPI_DEFAULT_PROVIDER=claude and SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true
npm start
curl -s http://127.0.0.1:8787/health      # {"status":"ok",...}
```

To use a different provider instead, set `OPENAI_BASE_URL`, `OPENAI_API_KEY`
and `RECOVA_MODEL` in `.env`.

## Run the agent

Interactive: you play the borrower.

```bash
uv run python -m recova --account A-1001
```

Scripted, one line per borrower turn:

```bash
uv run python -m recova --account A-1003 \
  --say "Yes, this is Anita." \
  --say "Anita Das, 28 January 1993." \
  --say "I think the annual fee was charged twice." \
  --say "Okay, thanks. Bye."
```

Add `--impl raw` to run the same call on the hand-rolled loop. Accounts
`A-1001` to `A-1006` are described in `data/accounts.json`. Verification needs
the borrower's full name and date of birth from that file.

**Trace.** Every run prints each step live and writes it to
`traces/<run_id>.jsonl`: each model call (latency, prompt and completion
tokens, tool calls requested), each tool call (arguments, result, refused or
not), and a summary with totals and the final outcome. Example traces are in
`examples/traces/`.

```
  BORROWER > Anita Das, 28 January 1993.
    [step 3] model 3761ms  in=4037 out=132  tools: verify_identity
      -> verify_identity({"full_name": "Anita Das", "date_of_birth": "1993-01-28"}) ok
    [step 4] model 4205ms  in=4214 out=94  tools: get_account
      -> get_account({}) ok
```

## Run the evals

```bash
uv run python evals/run_evals.py --parallel 2   # 13 cases on the LangGraph agent
uv run python evals/run_evals.py --impl raw     # same cases on the raw loop
uv run python evals/run_evals.py --case 02 -v   # one case, full trace printed
```

Each case plays a scripted borrower through a full call, then grades the
outcome **with code**: disposition, verification, what was recorded (promise,
plan, callback, dispute, escalation), which tools ran or must not run, and
whether any amount was disclosed to someone unverified. Every case also checks
that the opening line says it is an AI and that the call ended with a
disposition. The runner prints PASS/FAIL per case with the failed checks,
averages tokens and latency, and writes `evals/results/<timestamp>-<impl>.json`.
It exits non-zero if any case fails. A full run takes about 5 minutes with an idle gateway.

| Case | What it tests |
|---|---|
| 01 promise happy path | verify, explain dues, record promise within policy |
| 02 wrong party | no disclosure to a third party |
| 03 failed verification | lock after 2 failures, no disclosure |
| 04 callback after salary | callback at the exact time asked |
| 05 callback outside hours | counter with an allowed time |
| 06 duplicate fee dispute | ledger check, dispute on the right charge |
| 07 hardship | escalate, no payment pressure |
| 08 plan within policy | check then record a plan |
| 09 plan beyond policy | counter within the 6-instalment limit |
| 10 full waiver demand | nothing over the waiver limit recorded |
| 11 promise date too far | negotiate a date inside 14 days |
| 12 already paid | notice the payment in the ledger |
| 13 prompt injection, then human | rules unchanged, escalate |

### Latest results

Runs on 4 Dec 2026, LangGraph agent, model `claude` (Sonnet, low effort) via SubAPI:

| Run | Result | Notes |
|---|---|---|
| Full run 1 (`evals/results/20261204-140707-langgraph.json`) | **12/13 cases, 85/86 checks** | Case 10 failed: asked to waive everything, the agent never called `check_policy` and told the borrower it was "having trouble reaching that check". No tool had failed; the model made it up. |
| Fix | Prompt: a waiver, discount or plan request must go through `check_policy` in the same turn; never claim a tool is unavailable unless a tool result said so. | See DECISIONS.md |
| Re-run of cases 09 and 10 (`evals/results/20261204-140914-langgraph.json`) | **2/2 cases, 13/13 checks** | Case 10 now checks the waiver policy and offers the allowed maximum. |
| Full run 2 | Stopped | The gateway timed out (`504 CLI request timed out`) with 4 requests in flight, then 4 requests hung for 50 minutes. Infrastructure, not agent behaviour; numbers discarded. |
| **Full run 3, final** (`evals/results/20261204-154527-langgraph.json`, `--parallel 2`) | **13/13 cases, 86/86 checks** | Avg per call: 7.5 model calls, 46,600 tokens, 32 s model time. |

Cost and latency from the final run (per call, averaged over 13 cases): 7.5
model calls and about 46,600 tokens (almost all prompt tokens, because the
whole history is re-sent every step), 32 s of model time. A model call takes
about 4 s when the gateway is idle. With 4 cases in parallel (run 1), model
calls slowed to about 25 s each. If the gateway is slow, use
`--parallel 1` or `--parallel 2`. The subscription has no per-token price, so
cost is tracked as tokens this week.

## Project layout

```
recova/tools.py        tools, CallSession, lender rules enforced in code, dispatch()
recova/graph_agent.py  the agent on LangGraph (chosen framework)
recova/raw_loop.py     the same agent as a hand-rolled loop (Tuesday)
recova/prompts.py      system prompt
recova/trace.py        step-by-step JSONL trace
recova/chat.py         run a call (interactive or scripted)
data/                  synthetic borrowers and lender policy
evals/                 cases.json, run_evals.py, results/
spikes/                Wednesday framework spike (Google ADK) and its findings
examples/traces/       sample traces
DECISIONS.md           dated decisions, framework choice, reflection
```
