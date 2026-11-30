# Decision log

## 2026-12-02 — Starting Wednesday, on a compressed week

Week 1 began Monday; I started Wednesday. Monday's framing, Tuesday's raw loop
and Wednesday's framework choice all land today. The cut: the playbook asks for a
three-framework shortlist with two-hour spikes on the top two. I will shortlist
three and spike **one**. Recorded here rather than hidden, because an
undocumented shortcut looks like a gap.

## 2026-12-02 — Problem: rejected two framings before this one

**Rejected: full campaign automation** (the RateGain statement as written —
occupancy analysis, segmentation, offer selection, content generation, timing).
Not because of scope, though it is four projects. Because Week 3 is
unanswerable: "offer relevance" and "campaign quality" have no ground truth
without live guests. I would hand-label to my own taste, build a judge that
agrees with my taste, and report agreement with myself. Applying the playbook's
weakened-agent test kills it outright — a judge scoring "offer relevance" cannot
distinguish a good offer from a plausible one, so a deliberately broken agent
would score the same.

**Rejected: discount allocation with solver ground truth.** Fixes the evaluation
problem — regret against the solver optimum is a real number. But it creates a
worse one: if a solver computes the optimum instantly and provably, the agent's
ceiling is *tying with it*, slower. "94% of optimal" is a bad result to present,
and the correct response from a reviewer is "then ship the solver".

**Chosen: constraint translation.** The agent does not allocate. It turns prose
business rules into a formal constraint set, invokes the solver, and resolves
infeasibility when rules conflict. This is the part a solver provably cannot do,
so the agent is not competing with it. Ground truth stays objective: a canonical
constraint set per scenario, scored on precision and recall.

## 2026-12-02 — Why this needs an agent at all

The test I am applying: *an agent is justified when the information it needs does
not exist until it acts.* Here, feasibility is unknowable until a constraint set
is proposed and rejected. The solver's rejection names the conflicting subset,
and that determines what the agent does next. Variable path, decided by findings.

This is the claim most likely to be challenged, so it gets a measurement, not an
argument: a single-call baseline with no solver access, run on the same
scenarios. If it matches the agent, the agent is not justified and this entry
gets amended.

## 2026-12-02 — Model access via SubAPI, not a paid key

Using the team's SubAPI gateway over the Claude Code subscription. Two
constraints this imposes, both of which shape the build:

1. **Tool calling is emulated, not native.** SubAPI prompts for JSON matching a
   schema (`src/protocol.js`); `function.strict` is rejected and `tools` cannot be
   combined with `response_format`. So: few tools, flat schemas, and the harness
   must survive malformed tool calls. That is Week 2's theme arriving early.
2. **No conversation state.** Every request resends the full history, so long
   infeasibility loops get expensive. The agent needs a step cap from day one.

Defaults are `sonnet` at `low` effort. Opt into more per request, not globally —
it is a shared team subscription.

## 2026-12-02 — Python, PuLP

Python because every framework I will compare tomorrow targets it. PuLP because
it is open source, which the flag-off call set as the default expectation for
client-facing work; a paid solver would need a justification I do not have.

## Open questions

- Hard versus soft constraints: does the agent need to distinguish them, or is
  "contractual" always hard? Prose will not always say.
- How many infeasibility rounds before it should give up and report?

## 2026-12-02 — Raw loop built by hand: what hurt

Built with no framework first, deliberately. Both paths work: S001 produces an
allocation, S003 detects the conflict, names the rule, explains why using the
elasticity numbers, and refuses to fabricate an allocation. 3-4 model calls per
run, roughly 35 seconds, ~25k prompt tokens.

Friction, in the order it cost me time — this is the shortlist criteria for
tomorrow's framework spike:

1. **Message plumbing.** `model_dump(exclude_none=True)` drops `content` when it
   is None, which the gateway rejects; `model_dump()` leaks fields it also
   rejects. I now construct the assistant turn by hand. A framework should own
   this entirely.
2. **Tool schemas and dispatch by hand.** Compounded by emulated tool calling:
   nested schemas are fragile, so constraints pass as a JSON string that I parse
   myself. Any framework assuming native function calling will fight the gateway.
3. **No conversation state.** Every step resends the whole history — 25k prompt
   tokens for a 4-step run on a small problem. Framework must offer history
   trimming or summarisation, or Week 2's cost work starts from a bad baseline.
4. **Telemetry written by hand.** Tokens, latency and tool results per step are
   all manual. If a framework gives me traces for free, that is worth a lot.
5. **Error paths are mine.** Malformed tool arguments are caught and handed back
   to the model as text. Works, but it is ad hoc.

## 2026-12-02 — Finding: revenue alone is not a valid metric

On S001 the agent read "midweek" as Tuesday-Thursday; the answer key says
Monday-Thursday. Its constraint set was therefore *looser* than the truth, and
it reported revenue of 2,683,125 against the true-constraint optimum of
2,678,175 — it scored **better than optimal by breaking a rule**.

So regret can be negative, and a grader that optimises on revenue alone would
reward constraint violations. Constraint precision and recall are the primary
metric; revenue regret is only meaningful conditional on the constraint set
being correct. Week 3 eval design follows from this.

**Open question, needs a decision tomorrow:** the prose says "midweek" without
defining it, so the disagreement above is a flaw in my data, not the agent.
Either the generator states the days explicitly, or the grader accepts any
contiguous midweek reading. Testing ambiguity is worthwhile (case E005), but it
should be deliberate in one case, not accidental in all of them.

## 2026-12-02 — Baseline experiment: the agent was not justified, then it was

Ran the no-tools baseline — same model, same prose, same scenario data inlined,
one call, no solver — against the agent on the five original scenarios.

| metric | agent | baseline |
|---|---|---|
| constraint F1 (lenient) | 1.00 | 1.00 |
| constraint F1 (strict) | 0.77 | 0.77 |
| feasibility accuracy | 1.00 | 1.00 |
| tokens | 154,210 | 16,765 |
| latency | 189s | 64s |

**A dead heat on quality at nine times the cost.** On that test set the agent is
not justified, and the honest recommendation would have been to ship the single
call.

Before accepting that, one hypothesis: the infeasible case was too easy. An 85%
occupancy floor against a 10% discount cap can be settled by arithmetic, and the
scenario data handed the model the baseline occupancy and the elasticities, so
it never needed the solver.

So I generated **near-miss** scenarios: binary-search the highest occupancy floor
each scenario can actually achieve, then set the floor either exactly at it
(feasible) or two points above it (infeasible). No arithmetic shortcut exists.

| metric | agent | baseline |
|---|---|---|
| feasibility accuracy | **1.00** | **0.50** |
| constraint F1 (lenient) | 1.00 | 1.00 |
| tokens | 117,999 | 13,708 |

The baseline got **both** near-miss infeasible cases wrong, confidently declaring
them feasible. The agent got all four right.

### What this actually establishes

1. **Constraint extraction does not need an agent.** Identical F1 on every set.
   It is a text task, and the tools contribute nothing to it.
2. **Feasibility determination does need the solver**, but only on hard cases.
   On obvious ones the model reasons it out; near the edge it guesses, and
   guesses optimistically — the dangerous direction, since it would hand a
   revenue manager a plan that cannot be executed.
3. **So the agent earns its place on exactly one thing**, and the current
   architecture pays 9x on every case to buy it on a minority.

### Consequence for the design

Extract with one call; call the solver to check; enter the loop only when the
check fails. The feasible majority costs one call plus one solve, and the
infeasibility repair loop — the genuinely agentic part — runs only when there is
something to repair. That is a difficulty router, arrived at from evidence
rather than chosen because it sounded sophisticated. Week 2 work.

### Also learned, the hard way

A single transient 502 from a failed CLI spawn (53ms, not a rate limit) killed a
three-minute eval run, because the client sets `max_retries=0` to protect the
shared subscription. Added a bounded retry — three attempts, exponential backoff,
5xx and connection errors only, never 429 — and made the eval runner record a
failed scenario as a zero instead of losing the whole run.

## 2026-12-02 — Closed: the "midweek" ambiguity was mine, and it was hiding the score

Open question from this morning, now settled. The generator wrote "midweek" and
"weekend" without saying which days. The answer key meant Monday-Thursday; the
model read Tuesday-Thursday. Every strict score in the suite paid for my word.

Decision: the generator names the days. "Monday through Thursday", "Friday and
Saturday". The vague phrasings survive behind `rule_min_occupancy(vague=True)`
so ambiguity can still be tested — but deliberately, in the case that tests it
(E005), not accidentally in all of them.

Effect, same five scenarios, same prompt, nothing else changed:

| strict F1        | before | after |
|------------------|--------|-------|
| agent            | 0.767  | 1.000 |
| no-tools baseline| 0.767  | 1.000 |

Both systems, every scenario, perfect. So the entire strict/lenient gap was the
undefined word. That is worth saying plainly: for a day I had an error bar on my
own measuring instrument and was reporting it as a property of the model. The
lenient mode existed to work around it; now strict is the number I quote, and
lenient stays only as a diagnostic for date-scope errors.

**And it cost the agent some of its justification.** The near-miss result from
this morning — baseline feasibility accuracy 0.50 against the agent's 1.00 —
partly reflected the baseline misreading dates, not failing at arithmetic. On
the fixed data the same four scenarios give:

| near-miss (n=4)      | agent | baseline |
|----------------------|-------|----------|
| feasibility accuracy | 1.00  | 0.75     |

Still in the agent's favour, by much less. The honest reading is that n=4 cannot
carry the argument either way, which is why the set is being grown to 12 before
anything is claimed from it.

---

## 2026-12-02 — Framework spike: Pydantic AI

Shortlist of three, scored against the five friction points the raw loop
produced rather than against documentation:

- **LangGraph** — explicit state machine, checkpointing, resumable runs. Fits a
  loop that will need a difficulty router in Week 2. Rejected for the spike: the
  graph machinery is worth paying for when the control flow is complicated, and
  mine is four steps. Keep as the Week 2 candidate if the router grows branches.
- **OpenAI Agents SDK** — closest to the client already in use, sessions for
  history, tracing built in. Rejected: it leans on native function calling and
  structured outputs, and SubAPI emulates the first and rejects `strict` on the
  second. Highest risk of fighting the gateway.
- **Pydantic AI** — typed tools, model-agnostic, usage accounting, validation
  retries. Spiked.

`src/agent_pydantic.py` is the same agent: same system prompt, same three tools,
same `run(scenario_id)` contract, so `run_eval.py --system pydantic` scores it
beside the others.

**Scorecard against the five friction points:**

1. **Message plumbing — solved.** The hand-built assistant turn, the
   `model_dump(exclude_none=True)` trap, the tool-result wiring: all gone. This
   was the single largest time sink and the framework owns it completely.
2. **Tool schemas — solved, and better than expected.** The raw loop passes
   constraints as a JSON string because nested schemas looked fragile under
   emulated tool calling. The spike passes a typed `list[Constraint]` and lets
   Pydantic generate the schema. It worked on every scenario. My JSON-string
   workaround was a precaution I never actually tested — worth noting that I
   carried it for a day on an assumption.
3. **Conversation state — not solved.** Per-call prompt tokens still climb
   6,001 → 7,657 → 8,423 → 10,387 across a four-step run. The framework keeps
   the history for me but trims nothing by default. Week 2's cost work is
   unchanged by this choice.
4. **Telemetry — half solved.** Per-response token counts come free from
   `result.usage` and the message history. Per-step latency does not; it needs
   OpenTelemetry/Logfire wiring I did not do. My hand-rolled loop gave me more
   detail than the framework does out of the box.
5. **Error paths — partly solved.** Validation failures become `ModelRetry`
   automatically. Transient 5xx do not: the bounded retry from `src/agent.py`
   has no equivalent here, and would have to be rebuilt at the http client.

**What it costs**, same five scenarios, identical outcome quality:

| original set (n=5) | raw loop | Pydantic AI |
|--------------------|----------|-------------|
| strict F1          | 1.000    | 0.982       |
| feasibility acc    | 1.00     | 0.80        |
| model calls        | 19       | 21          |
| tokens             | 161,896  | 192,531     |

19% more tokens for the same work — the generated schema for the nested
`Constraint` model is larger than my flat string parameter, and it is resent
every call.

**Decision: adopt Pydantic AI for Week 2, with the retry and trimming rebuilt
on top.** Points 1 and 2 are where the time went, and the token overhead is a
problem the router has to solve anyway. Points 3-5 are now explicit Week 2 work
rather than things I assumed a framework would hand me.

Two things logged against it. The interpreter segfaulted at shutdown after one
five-scenario `run_sync` eval — results were already written so nothing was
lost, but the exit code is then meaningless and CI would call the run a
failure. It does not reproduce from importing `pydantic_ai` alongside PuLP, so
it needs a real run to trigger and the cause is not established; most likely
async client teardown. Flagged, not diagnosed. Second, it prints a startup
banner unless `PYDANTIC_AI_NO_BANNER=1` is set, which the module now sets
itself.

---

## 2026-12-02 — Error taxonomy, and the failure it found

An averaged F1 hides which thing went wrong, and different failures need
different fixes. `src/grader.py` now classifies each run: `ok`,
`silent_relaxation`, `false_feasible`, `false_infeasible`,
`invented_constraint`, `missed_constraint`, `wrong_date_scope`.

It immediately separated two failures I had been treating as one number:

- **`false_feasible`** (baseline, S104). Constraint set perfect, feasibility
  call wrong. It has no solver, the answer is two points from the achievable
  maximum, and it guesses optimistically. This is the failure the agent exists
  to prevent.
- **`silent_relaxation`** (Pydantic spike, S003). The agent called
  `validate_constraints`, was told the set was infeasible and which rule
  conflicted — and then called `validate_constraints` again with the occupancy
  floor removed, got `feasible: true`, and solved. It produced a confident
  allocation for a problem that has no solution under the stated rules.

The second one matters more. The system prompt explicitly forbids it ("do not
quietly drop a rule"). The prompt lost. Nothing in the architecture prevents a
second validate-and-solve with a weakened set, so the only thing standing
between the user and a fabricated plan is the model's compliance — which is not
a control.

It is intermittent: the raw loop got S003 right, and a standalone spike run of
S003 got it right and asked which rule to relax. One occurrence is enough. A
failure mode that appears sometimes and is invisible in the output is worse than
one that appears always.

**Week 2 harness item, concrete:** the tool layer refuses `solve` on a
constraint set smaller than the one the agent first submitted, unless a
`relaxation_approved` argument names the dropped rule. Make dropping a rule
something the agent has to do out loud.

**Also added:** `run_eval.py` now stores each system's predicted constraints in
the results file, and `--regrade` re-scores saved runs with no model calls.
Changing the grader should never cost API budget — this morning it did.

---

## 2026-12-02 — Verdict on the near-miss set (n=12): the baseline has no signal at all

Twelve edge-case scenarios, six feasible and six not, each floor sitting on or
two points above the achievable maximum. Both systems, clean data.

| near-miss (n=12)     | agent   | baseline |
|----------------------|---------|----------|
| strict F1            | 1.000   | 1.000    |
| feasibility accuracy | **1.00**| **0.50** |
| `false_feasible`     | 0       | 6        |
| tokens               | 343,312 | 43,334   |
| latency              | 594s    | 213s     |

The 0.50 is not noise around a coin flip. Broken down:

- feasible scenarios (S101, 103, 105, 107, 109, 111): baseline **6/6 correct**
- infeasible scenarios (S102, 104, 106, 108, 110, 112): baseline **0/6 correct**

It answers "feasible" every time. Its accuracy is exactly the base rate of the
set, and it would read as 100% on a suite that happened to contain only
solvable problems. It has zero discriminative power on the only question that
needed one. The agent is 12/12.

This is a better result than this morning's apparent 0.50, because it is the
same number for a understood reason rather than an accident of my data. And it
corrects the n=4 reading too: the baseline looked right on S102 in the four-case
run, which was luck, not detection.

**What is now established, and what is not:**

1. Constraint extraction does not need an agent. Strict F1 1.000 for both
   systems on both sets, every scenario, no invented and no missed rules. Six
   model calls per scenario buy nothing here.
2. Feasibility at the edge does need the solver, absolutely and not marginally.
   A language model asked to judge whether a 59% occupancy floor is reachable
   given elasticities and a budget does not reason about it — it agrees.
3. The agent's advantage is entirely the solver, not the loop. Nothing here
   shows the multi-step reasoning is worth anything on its own.
4. Not established: that any of this transfers outside my synthetic demand
   model. It does not and the demo will say so.

**So Week 2's router is not a difficulty router.** Difficulty cannot be judged
in advance — that is the very thing the baseline fails at. The correct shape
follows directly from the three findings:

    extract constraints          one model call
    solve                        no model call, it is a CBC run
    if infeasible: enter loop    explain, name the conflict, propose relaxation

The feasible half costs one call plus a solve. The loop runs only where there
is something to repair, and then only to explain it. Projected on this set:
roughly 160k tokens against the current 343k, with the 12/12 feasibility record
intact, because the solver is what produces that record and it is still called
every time. That is a projection from the measured per-call costs, not a
result; it gets measured on Thursday.

The `silent_relaxation` guard goes in at the same time. A router that enters the
repair loop only on infeasibility is a router that spends all its agent budget
in exactly the situation where the agent has already been observed dropping the
rule and solving anyway.

---

## 2026-12-05 — Is this actually agentic? Measured: mostly not

Asked of my own project, so I measured it instead of arguing about the word.
`src/analyse_paths.py` reads every saved trace and reports the distinct
tool-call sequences per scenario.

**42 of 44 runs (95%) took their scenario's most common path.** There are only
two paths in the whole suite:

    feasible    get_scenario_data -> validate_constraints -> solve -> final
    infeasible  get_scenario_data -> validate_constraints -> final

Which one runs is decided by a single boolean: whether `validate_constraints`
came back feasible. The prose varies a lot between runs — 29k to 58k tokens on
the same scenario — but the control flow almost never does. As built this is an
LLM-powered pipeline with one conditional, not an agent in any demanding sense.

The two deviations are worth naming, because they are the only occasions the
system chose its own next action:

- S001 once: `validate -> solve -> validate -> solve`, a retry.
- S003 once: `validate -> validate -> solve` — the `silent_relaxation` failure,
  where it dropped the conflicting rule and solved anyway.

So in 44 runs the only genuinely self-directed decision the agent made was to
break a rule it had been told not to break. That is not an argument for more
autonomy; it is an argument for putting the guardrail in the tool layer.

**This agrees with the baseline experiment from the other direction.** That one
showed extraction needs no agent — a single call ties it at a ninth of the
cost. This one shows that where there is no decision to make, the loop does not
make one. Both point at the same Week 2 design: an explicit router rather than
a loop that pretends every case is hard.

**What is honestly not built yet:** the genuinely agentic behaviour — propose a
relaxation, re-validate, iterate toward a feasible set. Today the agent stops
and asks the human which rule to relax, which is correct behaviour and also an
admission that the interesting part is Week 2's.
