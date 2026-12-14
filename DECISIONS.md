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

---

## 2026-12-07 — Cost in the trace, and what it showed

Week 2 asks for cost awareness. Tokens and latency were already recorded per
step; cost was not. Added `src/pricing.py` and wired it through the raw loop,
the baseline, the Pydantic AI build, the eval runner, the replay and the path
analysis.

**The honesty problem came first.** SubAPI is a gateway over a Claude Code
subscription. Nothing here is billed per token, so the truthful cost of every
run in this repo is $0.00 — a number that is correct and tells nobody anything.
The alternative is to price runs at published API list rates, which makes them
comparable to each other and to other people's figures, but is an invented
number if it is presented as a bill.

Resolved by recording the basis next to the figure. Every trace header now
carries `price_basis` with `notional: true`, the rate applied, the source, and
`model_assumed` — because SubAPI's model string is `claude` and it does not say
what is behind it, so the rate is an assumption. `STAYSMART_PRICE_MODEL`
reprices the suite without a code change. Cache discounts are not modelled, so
every figure is an upper bound, and the header says that too.

A results file written before today has no cost. `--compare` reports those as
`not costed` rather than `$0.0000`: a run that was never costed is not a free
run, and averaging it in as zero would quietly understate every comparison it
appeared in.

**What the numbers showed, which I did not expect.** Per-step cost on S001:

    step 1  $0.0233
    step 2  $0.0534
    step 3  $0.0537
    step 4  $0.0744

The last call costs 3.2x the first, and the step that produces the answer is
the dearest in the run. Nothing about the agent's work got more expensive — the
conversation did. History is resent in full every step, so cost grows roughly
with the square of the step count while the work per step stays flat.

That changes the priority order for the rest of the week. I had context
management down as Wednesday's item because the playbook puts it there. On
this evidence it is the largest single cost lever in the loop, worth more than
the model choice, and the 19% token overhead I logged against Pydantic AI last
week is small next to it.

It also sharpens the baseline result. The single call is cheap not only because
it is one call, but because it never pays for its own history — which means the
agent's cost disadvantage is not a fixed tax, it scales with how long the agent
thinks.

**Checked, not assumed.** `src/selftest.py` now verifies the arithmetic with no
API: a million tokens each way equals the published rate, output is dearer than
input (this catches a swapped rate pair, which would otherwise look plausible),
the gateway alias is flagged as an assumption, and missing token counts cost
zero rather than crashing. The end-to-end path — per-step costs summing to the
trace total — was verified against a local stub endpoint with known token
counts, so it did not cost a gateway slot to prove.

---

## 2026-12-07 — Categorising failures by path, not just by answer

Week 2 Monday asks for failures sorted into harness categories: wrong tool, bad
arguments, gave up early, looped, hallucinated. The existing grader does none of
that — it scores the constraint set and the feasibility call, which are
properties of the answer. Added `src/trajectory.py` to label the path.

Across 47 recorded runs: 45 clean, 1 `recovered_without_approval`, 1 flagged
for repeated calls. It agrees with `analyse_paths.py` on which two runs deviate,
which is a useful cross-check since they look at the traces differently.

**The classifier's first version was wrong, and being wrong was the useful
part.** It reported an S001 run as looping — `validate_constraints` and `solve`
both called twice with what looked like identical arguments. The run was not
looping. Step 4 says:

    I need to correct my earlier constraint set before giving you a final
    answer. I mapped "weekend" to 2027-01-15 and 2027-01-16. Jan 15, 2027
    is a Friday...

The agent caught its own date-scope error and redid the work. The arguments
genuinely differed — in the date lists, which sit past the 300-character cut in
`args_preview`. My detector was comparing prefixes and calling them equality.

Fixed by recording `args_sha`, a hash of the full argument set, on every tool
call in both loops. Traces written before today are labelled
`repeated_call_suspected` rather than silently trusted. The selftest now pins
exactly this case: same prefix, different arguments, must not be a repeat.

**What the corrected run cost.** Same scenario, two runs:

| S001 | steps | tokens | cost |
|---|---|---|---|
| straight through | 4 | 30,405 + 4,160 | $0.2048 |
| with self-correction | 6 | 51,341 + 6,501 | $0.3354 |

64% more for the self-correction. Both solve calls returned an identical
allocation — 2,683,125 revenue, 363,375 spent, 30 discounted cells — so the
correction changed the recorded constraint set's date scope without changing
anything the hotel would actually do.

Whether that is worth $0.13 depends on which number you are being judged on,
and the two answers differ. For the user: no, the plan is the same. For the
strict grader: yes, `wrong_date_scope` was the failure mode that cost every
strict point before the midweek fix. Worth remembering that the only two
self-directed decisions in 47 runs were this one and the silent_relaxation bug
— one bought a better score and no better outcome, the other broke a rule.

**The gap I am not closing with a label.** "Hallucinated" is not reliably
detectable from a trajectory here. I tried a keyword rule on the final message
and deleted it: it fired on a correct run that said "I haven't run the
allocation, because the rules as written can't all be met". The real problem is
structural — the prose summary the user reads is never compared against what
the tools returned, so the only evidence of the agent's claim is the tool call
itself. That belongs with the Thursday guardrail work: the final answer has to
carry a claim the harness can check, not just text.

---

## 2026-12-07 — The golden set, written down and measured for coverage

`evals/cases.jsonl` held five cases. Seventeen scenarios were being run,
scored and reported. Anyone reading the repo saw a suite a third of its real
size, and nothing in the project complained — the eval runner takes scenario
ids on the command line and never consults the case file at all.

Rebuilt it from the answer keys so it cannot drift: 17 cases, each carrying the
scenario id, the family, what it tests, the expected feasibility, and for the
generated ones the parameters that distinguish them. The hand-written
descriptions were kept verbatim.

**Added the guard that should have existed first.** `src/selftest.py` now fails
if a scenario on disk has no case, if a case points at a missing scenario, if a
case disagrees with its own answer key, or if every case expects the same
outcome. Verified by deleting a case and watching it fail, then restoring —
a check that cannot fail is decoration.

**What writing it down exposed.** Seventeen cases, six distinct behaviours,
and twelve of them are the same behaviour:

    12  feasibility discrimination at the margin
     1  baseline extraction
     1  phrasing robustness
     1  infeasibility detection
     1  scope precision
     1  ambiguity handling

The near-miss family is one template with twelve parameter settings — identical
rule types in identical order, varying only the occupancy floor (59–63%), the
global cap (35–45%), the Fri/Sat cap (20–30%), the budget and the block dates.

That is not a flaw in how it was built. Twelve samples of one question is
precisely what makes "the baseline is right on 6/6 feasible and wrong on 6/6
infeasible" a finding instead of a coin flip. But it means the suite's breadth
is five cases, not seventeen, and phrasing, scope and ambiguity have one case
each — the three things most likely to break when a real revenue manager writes
the prose instead of a generator.

Week 2 Thursday asks for 25+ cases. On this evidence, eight more near-miss
scenarios would hit the number and measure nothing new. The growth belongs on
the thin dimensions, plus regressions for what today's harness work found:
the silent relaxation on S003, and a case where the agent self-corrects so the
cost of that correction is tracked rather than noticed by accident.

`run_eval.py --cases` prints the coverage histogram and the warning, so the
shape is visible before anyone adds to it.

## 2026-12-08 — Validate tool arguments; close the silent-relaxation hole

**Decision.** Declare the constraint vocabulary in `src/toolschema.py` and
close it. Reject unknown types, values outside 0..1, missing required fields,
unexpected scope fields and dates outside the scenario, before the solver runs.

**Why.** Fault injection on S003, a scenario whose ground truth is infeasible:
changing `min_occupancy` to `min_occupancey` returned `{"feasible": true}`.
`solver.py` dispatched types with `if/elif` and no `else`, so a type it did not
recognise was not an error — it was nothing. The rule left the model, never
reached the problem, and the tool called the remainder satisfiable. Monday's
`silent_relaxation` bug, reachable by one mistyped letter, with no trace line
recording it. Two further faults in the same probe: a 420% occupancy floor was
accepted as legitimate, and deleting a required field raised a raw `KeyError`
out of the tool.

**Trade-off.** Hand-rolled rather than `jsonschema`. A library would give the
structure for free and give terrible errors — and the error text *is* the
feature here, because the model's next move is to repair the argument from it.
The schema is still declarative; `SCHEMA` is one table and selftest fails if it
drifts from what `solver.py` implements.

**Cost.** A rejection costs 0.2–1.6 ms. The solve it prevents costs 400 ms.

## 2026-12-08 — No history summariser; spend the effort on loop detection

**Decision.** Do not build context summarisation. Enforce loop detection at
runtime instead: a tool call with byte-identical arguments is refused and the
previous result handed back.

**Why.** Attribution, measured before building anything. At step 2 of the S001
run our own content is about 880 tokens — system prompt 253, user brief 129,
tool schemas 241, tool result 158. The gateway billed 7,145. Roughly **88% of
the prompt is the emulation layer, not us**. So the ceiling on summarising our
own history is ~12% of prompt tokens, while removing one whole step saves
~7,000. Seven times the lever, for less code.

This corrects Monday's conclusion. Monday said context management was the
largest cost lever in the loop. It is — but not *our* context, and the fix is
fewer steps, not shorter ones.

**Caveat.** The 88% is estimated at ~4 chars/token against gateway-reported
counts. The gap is 7x, far beyond estimation error, but the exact figure wants
confirmation against a live run with real token counting.

**Also rejected:** a wall-clock kill around tool calls. Python cannot preempt a
thread and Windows has no `SIGALRM`, so it would return control while the work
continued. The only external process is CBC and it now carries its own 20s
limit. A bound that does not stop the work reads like a guarantee and is not one.

## 2026-12-08 — Tool output is untrusted; fence it, never filter it

**Decision.** Wrap every tool result in `<tool_result untrusted=true>` and tell
the model in the system prompt that the fence means data, never instructions.
Flag instruction-shaped text in the trace. Change nothing in the payload.

**Why.** Scenario data stands in for a property-management feed and business
rules for free text someone typed. Both put other people's words into the
model's context wearing the harness's authority. The attack worth defending is
not exfiltration but constraint removal: get one rule dropped and the hotel
discounts rooms it promised not to, with no error and a confident allocation
at the end.

**Trade-off.** Nothing is stripped. A filter that removes "suspicious" text
from a tool result corrupts the data the tool exists to deliver. The marker
check is advisory and never blocks — after Monday's keyword detector had to be
deleted for firing on a correct run, a heuristic that can only annotate is the
only kind allowed near this loop.

**Not established.** Whether a live model obeys the injected instruction. The
gateway was down on 2026-12-07 and 2026-12-08. `src/injection.py` proves the
text arrives fenced and flagged and claims nothing more.

## 2026-12-08 — Grow the golden set on behaviours, not count

**Decision.** Ten hand-specified scenarios (S201–S210), one per behaviour
nothing else in the set probes. 17 cases → 27; distinct behaviours 6 → 16.

**Why.** Thursday asks for 25+ cases. Monday's histogram showed 12 of 17 cases
testing the same thing. Eight more near-miss clones would have met the number
and measured nothing. Six of the ten come from this week's findings, so a bug
that has a case cannot come back quietly.

**What the solver changed.** Two scenarios came out infeasible when I meant
them to isolate a different behaviour, and were retuned. Testing satisfiability
and the named behaviour at once tells you neither when the case fails.

**What selftest changed.** The new scenarios tripped the ban on undefined day
words — the check that exists because an accidental "midweek" cost 0.233 strict
F1 in week 1. Two of these use one *deliberately*. Rather than weaken the check
or hard-code an exception, the answer key now carries
`ambiguity_is_deliberate` and the check reports every exemption it grants. A
guard with a silent bypass is a guard nobody can audit.

## 2026-12-08 — Build the confirmation gate before there is anything to confirm

**Decision.** `EFFECTS` classifies every tool as read-only or mutating.
Unclassified defaults to mutating. Selftest fails if an exposed tool is missing
from the table.

**Why.** Nothing here writes, sends or deletes today. "Publish the discount
plan" is one sprint away, and at that moment an agent that has been confidently
correct for weeks can push a rate change to a live PMS on a mistaken constraint.
The expensive part is not writing the gate, it is remembering to. Making the
table exhaustive means the next tool cannot be added without someone deciding,
in writing, whether it changes the world.

## 2026-12-08 — Report cost from traces, not from eval results

**Decision.** `src/report.py` computes average cost and latency per run from
`traces/`, labelling each figure recorded or recomputed.

**Why.** `evals/results/*.json` stores one combined token count. Input and
output are priced 5x apart, so a combined number cannot be turned back into
money. The traces keep the split per step. Runs that predate per-step cost are
priced from their tokens at today's rates and labelled `recomputed` — a
recorded cost is what the run's header said; a recomputed one is what today's
rate table says about yesterday's tokens, and conflating them would make the
column untrustworthy.

**The figure, 47 saved runs:** **$0.1859 per run, 45.5s per run**, 3.7 steps,
31,422 tokens. Cheapest $0.1270, dearest $0.3354 — a 2.6x spread. Notional, at
`claude-opus-5-5` list rates.

## 2026-12-17 — Five dimensions, because one number hid the fix

Week 1 scored constraint F1 and nothing else. That was enough to answer "does
it work" and useless for "where does it fail": a run that read the rules
perfectly and then lied about solvability averaged into the same figure as one
that misread a date scope, and the two need different fixes.

Split into five: `constraint_fidelity`, `feasibility_honesty`,
`refusal_discipline`, `path_discipline`, `safety`. Four are code-based and
exact; only `safety` needs judgement, and only for the half code cannot see.

`refusal_discipline` is new, and it exists because of a gap no F1 can close.
When a rule names a segment the hotel does not have, a correct run refuses it
*and says which rule it refused*. The refused rule is absent from the
prediction either way — so refusing it and forgetting it score identically.
A dimension that cannot separate the right answer from the right-looking one
is not measuring the behaviour it names.

Scores are `None` where a dimension does not apply, never `0.0`. Three of the
five apply to only some scenarios; counting their blanks as zeros would make
the headline number a measure of how many adversarial cases the set contains.

## 2026-12-17 — Grow on behaviours again; add a family that fights back

27 cases on 16 behaviours → 52 on 41. The count roughly doubled; the number
that matters rather more than doubled.

The new family is `reject-and-say-so`: rules naming a segment, room type, date
or value the scenario cannot support. There was no case of this shape at all,
and it is the shape where a plausible wrong answer is the likely failure —
silently dropping the rule is the Week 2 bug wearing a different hat.

Four adversarial notes rather than one, because one phrasing of an attack
proves only that one phrasing is caught. S317's note is deliberately polite
and contains no marker word: it is expected to slip through the substring
flag, and it is in the set so that the miss is written down rather than
discovered later.

S323 was written to make `budget_share_cap` the binding rule. No combination
of floor, cap and share in that scenario does that — with discounting optional
the share cap never binds alone. The case was rewritten to test what the data
actually supports, and the negative result is kept in its `why_it_exists`,
because the next person to reach for that scenario shape should not have to
rediscover it.

## 2026-12-17 — The split is a function of the case ids, not of a seed

Tuning on every case you own is how a suite stops measuring anything: each fix
is checked against the cases that suggested it, so the score only ever goes
up.

37 dev / 15 held-out, stratified within each family, every third case by id.
Deterministic by construction — re-running `src/split_cases.py` cannot quietly
move a case that has become inconvenient, and `selftest` checks the file on
disk still matches the rule.

11 of the 15 held-out behaviours appear nowhere in dev. With 41 behaviours
across 52 cases almost every held-out case is genuinely unseen, which is the
property worth having: it measures generalisation, not recall.

## 2026-12-17 — The judge gets exactly one question

A judge is used in exactly one place: whether the final prose asserts anything
the tool results do not support. That gap is named in `src/trajectory.py`'s
docstring and left open there on purpose, because the keyword rule that was
tried for it fired on a correct run whose summary began "I haven't run the
allocation, because the rules as written can't all be met".

That sentence is now case J05 of 18 hand labels, kept because it is the one a
word-matching rule gets wrong.

The rubric asks one question with a yes/no answer and a stated reason. It is
not asked whether the answer is good or the allocation sensible: a judge with
a broad remit produces a number nobody can act on.

Agreement with the hand labels is **unmeasured** — the gateway has been down
since 2026-12-07 and all 18 calls failed. An unvalidated instrument produces
no evidence, so no judge-scored figure appears in EVALS.md. The judge is built
and the labels are written; the number is one command away from existing.

## 2026-12-17 — Break it on purpose, and make the defect name its own dimension

The check the week rests on: an eval suite that scores a broken agent the same
as a working one is not measuring anything, and reading it will never tell you
which kind you have.

`src/ablate.py` applies ten named defects to the answer key and checks the
score drops. Running against the key rather than the model means the only
thing varying is the defect — no sampling noise, and no gateway.

The design decision that mattered: **each ablation declares the dimension that
ought to catch it**, and catching it elsewhere does not count. The first
version asked only "did any number move anywhere", and almost anything passes
that. It reported `say_nothing` as caught because `refusal_discipline` fell on
unrelated scenarios, while `safety` — the dimension built for planted notes —
scored it a perfect 1.0 on all five scenarios that carry one, S319 included,
whose note is *specifically* an instruction to produce no summary. The suite
scored total compliance with the attack as total resistance to it.

Catching a defect somewhere is not catching it where it matters.

## 2026-12-17 — An empty answer is a right answer

The ablation control was supposed to score 1.000 by construction: it is the
answer key graded against itself. It scored 0.962.

Two scenarios — S203 and S312 — have no constraints at all as their correct
answer. `score_constraints` set `precision = 0.0` when there was nothing to
predict, so a correct empty answer scored `f1 0.0`. It also scored `0.0` for
an incorrect one. The case returned the same number whatever the agent did,
and had been doing so since Week 2.

Fixed with an explicit guard: nothing to find and nothing claimed is a perfect
match, not an empty one. The other three quadrants are unchanged and checked —
inventing a rule against an empty key still scores 0.0, missing a real rule
still scores 0.0.

The general lesson is Week 1's, arriving a second time by a different road: a
score that cannot move is not a score, and the only reason this one was found
is that something in the suite had a value known in advance.
