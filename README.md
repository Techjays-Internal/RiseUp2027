# StaySmart AI — Discount Constraint Translation Agent

RiseUp 2027 engineering bootcamp · Saranya C P · started 2 Dec 2026

## Problem

**User.** A hotel revenue manager deciding how to spend a discount budget across
the low-occupancy weeks ahead.

They already know the maths is a solver's job. What they cannot hand a solver is
the half of the problem that lives in their head and in email threads:

> "Don't touch suites over the wedding block in January."
> "Corporate rates are contractual — leave them alone."
> "The GM won't sign off on anything deeper than 20% on a Friday."
> "We need 60% occupancy midweek or the restaurant loses money."

Today someone translates that prose into a spreadsheet by hand, gets a rule
wrong, and finds out when the GM rejects the plan.

**Task.** Given a scenario — dates, segments, demand curves, a budget — and the
business rules **in prose**, the agent produces a formal constraint set, runs the
solver, and when the constraints turn out to be mutually unsatisfiable, works out
which rules conflict and what to relax.

**Done looks like.** A formal constraint set that captures every stated rule and
invents none, plus an allocation that the solver confirms is feasible — or a clear
report naming the specific rules that cannot all hold at once.

## Why an agent, and not just a solver

A solver already finds the optimal allocation, so an agent that allocates would at
best tie with it, slower. That is not the job here.

The job is the half a solver cannot do: reading ambiguous prose and deciding what
it means formally. "The GM won't sign off below 20% on Fridays" — is that a hard
bound or a preference? Does "Friday" include the Friday inside the wedding block,
where suites are already excluded?

And the loop is real, because **feasibility is only discoverable by proposing**.
The agent writes a constraint set, the solver rejects it as infeasible and names
the conflicting subset, and the agent has to decide which rule to relax — using
the prose, which usually signals what is contractual and what is a preference.
How many rounds that takes depends on what the solver says. Nothing about the
path is fixed in advance.

**Division of labour:** the model handles language and ambiguity, the solver
handles optimisation. Neither pretends to do the other's job.

## Non-goals

Deliberately out of scope, so the evaluation stays honest:

- No campaign content, channels or send timing — those have no ground truth.
- No occupancy forecasting. Demand curves are inputs, not predictions.
- No real hotel data. Everything is synthetic, per the bootcamp data rule.
- The agent does not allocate. It specifies the problem; the solver allocates.

## Framework choice

The loop was built by hand first, deliberately, so the framework was chosen
against friction I had actually felt rather than against documentation. Both
implementations run the same agent — same system prompt, same three tools —
behind one `run(scenario_id)` contract, so `run_eval.py` scores them side by
side with the no-tools baseline.

| system | file | what it is |
|---|---|---|
| baseline | `src/baseline.py` | one model call, no tools, all data inlined — the control |
| raw loop | `src/agent.py` | hand-rolled loop, no framework |
| Pydantic AI | `src/agent_pydantic.py` | the same agent on a framework |

### Shortlist

- **LangGraph** — explicit state machine, checkpointing, resumable runs. Not
  spiked: the graph machinery earns its keep when control flow is complicated,
  and 95% of runs here take one of two fixed paths. Revisit in Week 2 if the
  router grows branches.
- **OpenAI Agents SDK** — closest to the client already in use, sessions for
  history, tracing built in. Not spiked: it leans on native function calling
  and `strict` schemas, and SubAPI emulates the first and rejects the second.
  Highest risk of fighting the gateway.
- **Pydantic AI** — typed tools, model-agnostic, usage accounting, validation
  retries. Spiked.

### What the framework fixed, and what it didn't

Scored against the five friction points the hand-rolled loop produced
(DECISIONS.md, "Raw loop built by hand"):

| friction | verdict |
|---|---|
| Message plumbing | **solved** — the hand-built assistant turn and the `model_dump(exclude_none=True)` trap are gone. The largest single time sink. |
| Tool schemas | **solved** — a typed `list[Constraint]` survives SubAPI's emulated tool calling. My JSON-string workaround was a precaution I had never actually tested. |
| Conversation state | **not solved** — prompt tokens still climb 6,001 → 7,657 → 8,423 → 10,387 across a four-step run. History is kept, nothing is trimmed. |
| Telemetry | **half** — per-response token counts come free from `result.usage`. Per-step latency needs OpenTelemetry wiring; the hand-rolled loop gave more detail out of the box. |
| Error paths | **partly** — validation failures become `ModelRetry` automatically. Transient 5xx do not; the bounded retry in `src/agent.py` has no equivalent and would have to be rebuilt at the HTTP client. |

### Measured, S001–S005

| metric | baseline | raw loop | Pydantic AI |
|---|---|---|---|
| strict F1 | 1.000 | 1.000 | 0.982 |
| feasibility accuracy | 1.00 | 1.00 | 0.80 |
| model calls | 5 | 19 | 21 |
| tokens | 17,238 | 161,896 | 192,531 |
| latency | 83s | 227s | 252s |
| failure modes | — | — | 1 × `silent_relaxation` |

**Read this table carefully, because it flatters the wrong system.** The
baseline ties both agents on constraint extraction at a ninth of the cost —
extraction does not need an agent at all. The agents only separate from it on
the near-miss set, where the floor sits within two points of what the scenario
can achieve:

| near-miss, n=12 | raw loop | baseline |
|---|---|---|
| feasibility accuracy | **1.00** | **0.50** |
| `false_feasible` | 0 | 6 |

That 0.50 is not a coin flip: the baseline is right on all six feasible cases
and wrong on all six infeasible ones. It answers "feasible" unconditionally.

**Scope, stated plainly.** Pydantic AI has been run on the five-scenario set
only; the raw loop and the baseline have run all seventeen. The framework's
0.80 is a single S003 run where the agent dropped the conflicting rule and
solved anyway. That is the same prompt and the same tools as the raw loop, so
it is a property of the design, not of the framework — but with n=5 I cannot
prove that, and the comparison stays uneven until the framework runs the full
set.

### Decision

**Adopt Pydantic AI for Week 2, with the retry and history trimming rebuilt on
top.** Friction 1 and 2 are where the time actually went. The 19% token
overhead is real and is a problem the Week 2 router has to solve regardless.
Frictions 3–5 become explicit work rather than things a framework was assumed
to handle.

Logged against it: the interpreter segfaulted at shutdown after one
five-scenario `run_sync` eval — results were already written, but the exit code
is then meaningless and CI would call the run a failure. It does not reproduce
from imports alone, so it is flagged, not diagnosed.

## How it is evaluated

Each scenario ships with a hand-authored canonical constraint set. Three metrics:

| Metric | What it catches |
|---|---|
| Constraint precision / recall | Rules missed, and rules invented that nobody stated |
| Infeasibility detection | Did it notice the contradictory pair, and name the right rules? |
| Revenue regret | Gap between its allocation and the solver run on the true constraints |

Baselines: a random allocation, and a single LLM call with no solver access
(`src/baseline.py`). The second one matters — it nearly killed this project.

**Result.** On straightforward scenarios the no-tools baseline matches the agent
exactly — strict F1 1.000 against 1.000, feasibility 1.00 against 1.00 — at a
ninth of the tokens. Constraint extraction does not need an agent.

On the twelve *near-miss* scenarios, where the occupancy floor sits on or just
above what the scenario can actually achieve, the picture inverts:

| near-miss (n=12) | agent | baseline |
|---|---|---|
| strict F1 | 1.000 | 1.000 |
| feasibility accuracy | **1.00** | **0.50** |
| tokens | 343,312 | 43,334 |

The 0.50 is not a coin flip. The baseline is right on all six feasible
scenarios and wrong on all six infeasible ones — it answers "feasible" every
time, so its accuracy is just the base rate of the set. Asked whether a 59%
occupancy floor is reachable given the elasticities and the budget, a language
model agrees rather than checks.

So the solver earns its place on exactly one question, and earns it completely.
The loop around it has not yet been shown to be worth anything on its own —
which is what Week 2's router is for. See DECISIONS.md.

**Honest limitation, stated up front:** this measures performance inside a
synthetic demand model. It is not evidence of real-world revenue uplift, and the
final demo will say so.

## Tools

| Tool | Returns |
|---|---|
| `get_scenario(id)` | Dates, segments, room types, demand curves, budget, prose rules |
| `validate_constraints(set)` | Feasible, or infeasible plus the conflicting subset |
| `solve(set)` | Allocation and expected revenue, or an infeasibility error |

## Setup

Model access runs through SubAPI, the team gateway over the Claude Code
subscription — no paid API key. Start it in WSL first:

```sh
cd /home/saranya/subAPI && npm start
```

`.env` here (never committed; `.env.example` has the shape):

```
OPENAI_BASE_URL=http://127.0.0.1:8787/v1
OPENAI_API_KEY=local-dev
OPENAI_MODEL=claude
```

Dependencies are pinned so the numbers below reproduce:

```sh
pip install -r requirements.txt
```

Solver: PuLP with CBC (open source, per the bootcamp preference for open-source
libraries). No paid services, no customer data — every scenario is synthetic
and generated by `src/generate_scenarios.py`.

## How to run the agent

Three interchangeable systems, same `run(scenario_id)` contract:

```sh
python src/agent.py S001           # raw loop, no framework
python src/agent_pydantic.py S001  # same agent on Pydantic AI
python src/baseline.py S001        # one call, no tools - the control
```

Each writes a step-by-step trace to `traces/<scenario>-<timestamp>.jsonl`:
one line per model call and per tool call, with tokens, latency and a preview
of arguments and results.

Try `S003` to see the infeasible path — the agent should name the conflicting
rule and refuse to produce an allocation rather than quietly dropping it.

## Regenerating the data

```sh
python src/generate_scenarios.py --count 5      # S001-S005
python src/generate_scenarios.py --near-miss 12 # S101-S112, edge cases
```

The generator solves every scenario before writing it and discards any whose
feasibility does not match its own answer key. Near-miss scenarios binary-search
the highest occupancy floor the scenario can actually achieve, then sit the
floor on it or two points above — so feasibility cannot be settled by
eyeballing the arithmetic.

## Is it agentic?

```sh
python src/analyse_paths.py
```

Reads every saved trace and counts the distinct tool-call sequences. The
answer, measured rather than asserted: 95% of runs take their scenario's most
common path, and there are only two paths in the suite — one for feasible, one
for infeasible — selected by a single boolean from the solver. As built this is
a pipeline with one conditional. The two runs that deviated were a retry and
the `silent_relaxation` bug. See DECISIONS.md.

## Demo fallback, no API needed

```sh
python src/replay.py --list
python src/replay.py evals/example-traces/infeasible-raw-loop-S003.jsonl --budget 100
```

Replays a saved trace at wall-clock pace — the same steps, tool arguments,
tokens and latencies as the real run — with no model calls and no network.
Three traces are kept in `evals/example-traces/`: the feasible path, the
infeasibility path, and a recorded `silent_relaxation` failure.

## Checks that cost nothing

```sh
python src/selftest.py
```

No model access, so it runs anywhere. It re-solves every answer key against the
solver, refuses any prose containing an undefined day word, confirms each
infeasible scenario yields a removable conflict, and checks the grader labels
`silent_relaxation` and `false_feasible` correctly. Every one of those guards
something that has already broken once.

## How to run the evals

```sh
python src/run_eval.py --system agent
python src/run_eval.py --system baseline
python src/run_eval.py --compare

# edge-case set
python src/run_eval.py --system agent --tag _nearmiss \
    --scenarios S101,S102,S103,S104,S105,S106,S107,S108,S109,S110,S111,S112
python src/run_eval.py --compare --tag _nearmiss

# re-score saved runs after changing the grader - no model calls
python src/run_eval.py --regrade
```

Results land in `evals/results/<system><tag>.json`, one row per scenario with
the predicted constraint set, both match modes, the feasibility call and a
failure-mode label.

### Failure modes

Scores are reported with a label, because an F1 of 0.91 can mean very different
things and the fixes differ:

| label | meaning |
|---|---|
| `ok` | constraints and feasibility both right |
| `silent_relaxation` | found the conflict, dropped the rule, solved anyway |
| `false_feasible` | claimed feasible with the rule set intact — guessed |
| `false_infeasible` | refused a problem that was solvable |
| `invented_constraint` | added a rule nobody stated |
| `missed_constraint` | dropped a stated rule |
| `wrong_date_scope` | right rule, wrong days |

### Match modes

`strict` compares date sets exactly. `lenient` compares only whether a
constraint is scoped or global. The two were far apart until the generator
started naming days instead of saying "midweek"; they now agree, and `strict`
is the number quoted. `lenient` stays as a diagnostic for date-scope errors.
