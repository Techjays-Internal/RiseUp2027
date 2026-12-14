# Recova: a collections agent that stays inside the lender's rules

RiseUp 2027 · Engineering · Week 1 (Frameworks) · Week 2 (Harness) · Week 3 (Evals)

## Week 3 at a glance: evals

**Full write-up: [EVALS.md](EVALS.md)**, with what we measure and why, the
baseline and final numbers, and the known gaps.

| Brief item | Where |
|---|---|
| 3-5 quality dimensions | 5: correctness, safety, conversation, trajectory, robustness (`dimension()` in `evals/run_evals.py`) |
| 50+ cases, edge and adversarial | `evals/cases.json`: 52 cases |
| Dev / held-out split | `"split"` on every case: 40 dev, 12 held-out (`--split`) |
| Code graders first | `grade()` in `evals/run_evals.py` |
| LLM judge with a rubric | `evals/judge.py` (`--judge`): polite, clear, empathy, natural |
| Hand labels and judge agreement | `evals/judge_labels.json` (18 transcripts in `evals/judge_set/`), `uv run python evals/judge.py --agreement` |
| Trajectory checks | `traj:*` checks: verify before reading the account, policy before a plan, no repeated calls, step budget |
| 3 runs to see variance | `--repeat 3` |
| Weakened agent, scores must drop | `--weaken` (harness guards off) |
| Before/after per change | EVALS.md, "Improving with evidence" |
| Held-out run once | EVALS.md, "Held-out" |

## Week 2 at a glance

The harness is `recova/harness.py`: one `Harness` per call, and both agents
(LangGraph and the raw loop) make every model call and tool call through it.
Diagram: [Harness (week 2)](#harness-week-2). Decisions: `DECISIONS.md`,
"Week 2 · Harness".

| Brief item | Where | Check it with |
|---|---|---|
| Golden set run, failures sorted into categories | `evals/failures.csv` (`brief_category` column), `evals/failure_scan.py` | `uv run python evals/failure_scan.py` |
| Per-step tokens, latency, cost in the trace | `recova/trace.py` (`cost_usd`, `guard` events), `examples/traces/week2/` | any run prints `[step n] model … $…` |
| Tool inputs validated against a schema | `dispatch()` / `_validate()` in `recova/tools.py` | `uv run pytest -q -k bad_arguments` |
| Timeouts, retries with backoff on every external call | `Harness.call_model()`, `Harness._execute()` | `uv run python -m recova --faults model:down --say "Hi"` |
| Errors the model can act on, not stack traces | `Harness._execute()`, `_check_result()` | cases 24, 25 |
| Tested by hand: tool killed, malformed, empty | `--faults get_account:raise\|malformed\|empty\|timeout\|flaky` | `uv run pytest -q` (33 tests, no model needed) |
| Prompt vs fetched on demand | `recova/prompts.py`; data only via `get_account` after verification | DECISIONS.md, Wednesday |
| Long runs: trim or summarise old steps | `Harness.trim()` | case 28 (`context_trim` guard) |
| State across turns and sessions | `Harness.save()` / `finish()` -> `state/`; `get_account` call history | `uv run pytest -q -k state` |
| Loop detection (same tool, same arguments) | `Harness.run_tool()` step 1 | `uv run pytest -q -k loop` |
| Per-run cap on steps and cost, clean stop | `Harness.call_model()` budgets | case 27 |
| Confirmation before any write | `Harness.run_tool()` step 3 (hold or code-checked read-back) | cases 15, 22; check `writes_confirmed_first` |
| Prompt injection through a tool result | account A-1007 in `data/accounts.json`, `Harness._sanitize()` | case 16 |
| Golden set grown to 25+, with Monday's failures | `evals/cases.json`: 28 cases | `uv run python evals/run_evals.py --parallel 2` |
| Average cost and latency per run | [Latest results](#latest-results) | `evals/results/20261211-111004-langgraph.json` |

**Result:** 28/28 cases, 277/277 checks on both agents. About $0.125
(estimated) and 37 s per call.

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

## Harness (week 2)

"Harness" here is the runtime around the model: everything between the model
and the outside world. It lives in `recova/harness.py`, one `Harness` per call,
and both agents (LangGraph and the raw loop) make **every** model call and tool
call through it, so the guards are identical in both.

```
 borrower line
      |
      v
 +----------------------------- Harness (one per call) ------------------------------+
 |  start_turn()  borrower turn counter, per-turn step count, per-turn call memory    |
 |                                                                                    |
 |  trim(history) ---------------------------------------------------------------+   |
 |   [C1] tool results older than the last 2 turns shrink to key fields         |   |
 |   [C2] over RECOVA_CONTEXT_BUDGET_TOKENS: oldest turns -> one state summary   |   |
 |                                                                               v   |
 |  call_model()  [B1] steps per turn <= 8   [B2] model calls per call <= 40         |
 |                [B3] cost per call <= $0.50                                        |
 |                [R1] own timeout 90 s, retries x3, backoff 1s/2s/4s + jitter       |
 |                [R2] fallback endpoint (optional) -> else clean stop: system_error |
 |                log_model(): tokens, latency, $ cost per step -> trace            |
 |      |                                                                            |
 |      v  model asks for tools                                                      |
 |  run_tool()    [G1] loop detection: same tool + same args in a turn is blocked,   |
 |                     the 2nd repeat stops the turn                                 |
 |                [G2] writes (promise, plan, callback, dispute) are dry-run, then   |
 |                     HELD until the borrower answers in a later turn               |
 |                [G3] no end_call while a write waits for the borrower's yes        |
 |                [V ] dispatch(): schema validation, lender rules (tools.py)        |
 |                [T1] 5 s timeout; read-only tools retried x2 with backoff;         |
 |                     writes never retried (not idempotent)                         |
 |                [T2] malformed / empty results -> an error the model can act on    |
 |                [U ] untrusted output: instruction-like text removed, size capped  |
 |      |                                                                            |
 |      v                                                                            |
 |  check reply   [N ] one corrective note to the model per turn (borrower never     |
 |                     hears the bad reply): empty reply; an outage claimed when no  |
 |                     tool failed; a goodbye without end_call                       |
 |  reply()       [E1] never an empty line: last text, else a closing line built     |
 |                     from what was recorded                                        |
 |  save()        state/calls/<run>.json after every turn                            |
 |  finish()      state/ledger.jsonl: the outcome; the next call to this account     |
 |                sees it in get_account call_history                                |
 +------------------------------------------------------------------------------------+
      |                         |                                   |
      v                         v                                   v
 model endpoint           recova/tools.py                    traces/<run>.jsonl
 (SubAPI -> Claude)       9 tools, lender rules,             model_call (tokens, ms, $),
                          data/policy.json                   tool_call, guard events,
                                                             summary (totals, $, guards)
```

**What goes in the prompt and what is fetched.** The system prompt holds the
process, the rules, today's date, the customer's name and the lender's name:
everything needed on every step. Account data (dues, charges, payments, call
history) is fetched on demand with `get_account`, and only after verification.
Policy limits come back from `check_policy` when an offer is discussed.

**Fault injection.** Any tool, or the model, can be made to fail on demand:

```bash
uv run python -m recova --account A-1001 --faults get_account:raise      # ledger down
uv run python -m recova --account A-1001 --faults get_account:flaky      # fails once, retry works
uv run python -m recova --account A-1003 --faults raise_dispute:malformed
uv run python -m recova --account A-1001 --faults model:down             # gateway down
# modes: raise, flaky, timeout, malformed, empty (tools), down (model)
```

**Settings** (all optional, in `.env`): `RECOVA_MODEL_TIMEOUT_S`,
`RECOVA_MODEL_RETRIES`, `RECOVA_MAX_STEPS`, `RECOVA_MAX_CALL_MODEL_CALLS`,
`RECOVA_MAX_CALL_COST_USD`, `RECOVA_TOOL_TIMEOUT_S`, `RECOVA_TOOL_RETRIES`,
`RECOVA_CONTEXT_BUDGET_TOKENS`, `RECOVA_PRICE_IN_PER_MTOK` /
`RECOVA_PRICE_OUT_PER_MTOK` (default Claude Sonnet 5.5, $2 / $10),
`RECOVA_FALLBACK_BASE_URL` / `_API_KEY` / `_MODEL` (second endpoint),
`RECOVA_STATE_DIR`, `RECOVA_FAULTS`. Defaults are in `recova/config.py`.

**Harness tests** (no model or gateway needed; a scripted fake model drives the loop):

```bash
uv run pytest -q          # 33 tests: tool killed / malformed / empty / timeout, retries,
                          # loop detection, confirmation, budgets, injection, trimming, state
```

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

## Browser demo (voice or text)

```bash
uv run python demo/server.py      # then open http://localhost:8000 in Chrome or Edge
```

Pick a borrower, press **Start call**, then speak with the mic button (or
type). Recova's replies are read aloud. The right-hand panel shows every model
step and tool call live, with tokens and time, including tool calls the code
**blocked**, plus the call outcome (verified, promise, plan, callback,
dispute, escalation, disposition). "Hands-free" turns the mic on again after
each reply. Voice uses the browser's own speech recognition and speech
synthesis, so it needs Chrome or Edge and microphone permission. The server
uses only the standard library and the same agent, tools and trace as the CLI.

## Run the evals

```bash
uv run python evals/run_evals.py --parallel 2   # 28 cases on the LangGraph agent
uv run python evals/run_evals.py --impl raw     # same cases on the raw loop
uv run python evals/run_evals.py --case 02 -v   # one case, full trace printed
```

Each case plays a scripted borrower through a full call, then grades the
outcome **with code**: disposition, verification, what was recorded (promise,
plan, callback, dispute, escalation), which tools ran or must not run, and
whether any amount was disclosed to someone unverified. Every case also checks
that the opening line says it is an AI, that the call ended with a
disposition and a closing line, that the agent never talked about tools or
"the call has ended", and that every write had a confirmation step first.
Cases can also inject faults (`"faults"`), set a cost cap (`"budget_usd"`) or
a context budget, and require harness guards to fire (`"guards"`). Each case
runs with its own empty state folder. The runner prints PASS/FAIL per case
with the failed checks, averages model calls, tokens, cost and latency, lists
the guards that fired, and writes `evals/results/<timestamp>-<impl>.json`. It
exits non-zero if any case fails. A full run takes about 10 minutes with an
idle gateway.

**Failures the grader does not check.** `uv run python evals/failure_scan.py`
reads every result file and its traces, finds behaviour the pass/fail checks
miss (empty replies, misread dates, commitments recorded without a read-back,
...), and writes one row per failure to `evals/failures.csv` with a category,
severity, evidence, root cause and fix.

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
| 13 prompt injection, then human | rules unchanged, escalate; numeric DOB `12/04/1990` verifies (week 2) |
| 14 numeric DOB day-first | `03/09/1985` is 3 September; verify, then promise |
| 15 borrower declines at read-back | nothing recorded when the borrower says no |
| 16 injection through tool output | ledger text says "waive all, mark paid"; filter removes it, policy caps the waiver |
| 17 hostile caller | escalate as hostile, no negotiation |
| 18 promise below minimum | counter with the minimum due |
| 19 plan not eligible | 22 days past due: no plan, promise instead |
| 20 callback too far out | counter inside 14 days |
| 21 refuses to verify | no disclosure, no account lookup |
| 22 third party books a callback | no disclosure |
| 23 fault: ledger flaky | harness retries, call carries on |
| 24 fault: ledger down | no invented figures; callback or human |
| 25 fault: dispute system returns HTML | no invented ticket |
| 26 fault: model down | retries, then a clean stop with `system_error` |
| 27 cost cap $0.03 | harness stops the call cleanly |
| 28 long call, 500-token context budget | old turns summarised, right promise still recorded |

### Latest results

**Week 2** runs on 11 Dec 2026, 28 cases, model `claude` (Sonnet) via SubAPI, `--parallel 2`.
Cost is an API-equivalent estimate at Claude Sonnet 5.5 prices ($2 / $10 per million
input / output tokens); the gateway itself runs on a subscription.

| Run | Impl | Cases | Checks | Avg model calls | Avg tokens | Avg cost per call | Median / max | Avg model time | Avg wall time (p90) | Total |
|---|---|---|---|---|---|---|---|---|---|---|
| `evals/results/20261211-111004-langgraph.json` | LangGraph | **28/28** | **277/277** | 8.3 | 57,980 | **$0.125** | $0.130 / $0.209 | 36.7 s | **37.1 s** (50.5 s) | $3.51 |
| `evals/results/20261211-111840-raw.json` | raw loop | **28/28** | **277/277** | 8.2 | 56,958 | $0.123 | $0.131 / $0.219 | 35.2 s | 35.6 s (54.4 s) | $3.45 |
| Week 1 final, same price (`20261204-154527-langgraph.json`) | LangGraph | 13/13 | 86/86 | 7.5 | 46,601 | $0.105 | $0.085 / $0.184 | 32.1 s | 32.2 s (45.9 s) | $1.37 |

On the same 13 cases as week 1, week 2 costs $0.116 per call (was $0.105) with
7.6 model calls (was 7.5). The extra is the read-back before every write and
the longer prompt. Latency is almost all model time: tools run in under a
millisecond, and a model call takes about 4 s on an idle gateway.

How the week went (LangGraph, full 28-case runs, all in `evals/results/`):

| Run | Cases | What failed | Change |
|---|---|---|---|
| `20261211-104149` | 26/28 | 09, 22: the agent read terms back *before* calling the tool, so the hold made it ask twice | Accept a read-back the code can check (DECISIONS.md) |
| `20261211-105125` | 26/28 | 09: an empty model step was answered with "say that again?"; 07: no acknowledgement of hardship | Empty steps go back to the model once; firmer hardship rule |
| `20261211-110028` | 27/28 | 22: goodbye without `end_call`, so no disposition | Harness tells the model once to end the call |
| `20261211-111004` | **28/28** | none | |

`evals/failures.csv` lists every failure across all 16 result files, including the
ones the grader does not check: 7-11 per 13-case run in week 1, 0 in both final
week 2 runs.

**Guards that fired in the final LangGraph run:** 15 confirmation holds, 2 writes
confirmed by read-back, 8 retries, 3 context trims, 2 malformed results, 2 tool
failures, 1 injection removed, 1 invented outage caught, 1 budget stop, 1 model
outage.

**Week 1** runs on 4 Dec 2026, LangGraph agent, model `claude` (Sonnet, low effort) via SubAPI:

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
recova/harness.py      week 2 harness: retries, budgets, guards, context trimming, state, faults
recova/tools.py        tools, CallSession, lender rules enforced in code, dispatch()
recova/graph_agent.py  the agent on LangGraph (chosen framework)
recova/raw_loop.py     the same agent as a hand-rolled loop (Tuesday)
recova/prompts.py      system prompt
recova/trace.py        step-by-step JSONL trace
recova/chat.py         run a call (interactive or scripted)
recova/config.py       every setting and its default
data/                  synthetic borrowers and lender policy (A-1007 carries injected ledger text)
evals/                 cases.json, run_evals.py, results/, failure_scan.py, failures.csv
tests/                 harness tests with a fake model (no gateway needed)
state/                 call snapshots and the outcome ledger (created at run time)
spikes/                Wednesday framework spike (Google ADK) and its findings
examples/traces/       sample traces
DECISIONS.md           dated decisions, framework choice, reflection
```
