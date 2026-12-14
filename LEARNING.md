# What this project taught, week by week

The code is the artefact; this page is the reasoning. Eighteen concepts,
in the order they were forced on me, each with the measurement or the bug
that produced it. Where a claim came from a number, the number is here.

Week 1 asked **can it do the task?** Week 2 asked **when it can't, what
happens?** — capability, then reliability. Almost every entry below is a
case of a measurement overturning something I believed before I measured.

---

## Week 1 — capability

### 1. The agent/solver boundary

The first real decision was deciding what *isn't* the agent.

Discount allocation is a mixed-integer linear program. PuLP and CBC solve
it exactly, every time, in roughly 400 ms. No language model should be
guessing at arithmetic that has a provably optimal answer.

So the agent's scope narrowed to the one part with no algorithm: turning
*"don't discount corporate bookings, and keep weekend occupancy above
60%"* into a typed constraint set. Two framings were rejected before this
one, both of which had the model doing arithmetic.

**Put determinism where determinism belongs, and hand the model only the
ambiguous part.**

### 2. Baseline before agent

The honest question is not "does the agent work" but "does the loop beat a
single prompt". So the no-agent path was measured first, and the decision
log entry is titled *the agent was not justified, then it was* — because on
the first measurement it wasn't. It only earned its tokens after the metric
was corrected, which is the next entry.

**Without a baseline, "the agent helped" is a belief, not a result.**

### 3. A metric you can game is not a metric

The obvious score was expected revenue. It is actively wrong: revenue goes
*up* precisely when the agent drops a constraint. The highest-scoring run
would be the one that ignored the rules.

The fix was to score **constraint fidelity** — F1 over the extracted
constraint set against ground truth — rather than outcome.

**An outcome metric tends to reward the exact failure mode you most need to
catch.** This is the most transferable idea in the project.

### 4. The eval set is code, and it has bugs

One scenario scored 0.233 strict F1 and I read it as model failure. It
wasn't. I had written "midweek" into a scenario brief without defining it
anywhere, so the *label* was ambiguous and no answer could have been right.

Telling **model error** apart from **label error** is a standing
obligation, not a one-off cleanup. It is why `selftest.py` now refuses
undefined day words in scenario prose, and why a deliberately ambiguous
case has to declare `ambiguity_is_deliberate` in its answer key — the check
prints every exemption it grants rather than letting one pass unnoticed.

### 5. Agency is a measured property, not a label

The question *is this actually agentic?* has an answer, and it was
**mostly not**: most runs executed the same fixed three-call sequence. That
is a pipeline wearing an agent costume.

Agency means the trajectory varies with the input. Knowing the real figure
tells you which failure modes are even reachable — and therefore which
guards are worth building.

### 6. Taxonomy before fixes

Categorising the failures surfaced one I had no name for, and therefore had
never looked for: `silent_relaxation`.

**You cannot fix what you cannot name, and you cannot count it either.**

### 7. A framework is a trade, measured on both arms

The Pydantic AI spike was run with real scenarios and real numbers, and the
log records what it fixed *and* what it did not. The question is never
"which framework is best"; it is "what does this one buy, at what price".

---

## Week 2 — reliability

### 8. Categorise by path, not only by answer

Per-step tokens, latency and cost, and then trajectories grouped by the
route taken rather than the answer returned.

A run that reaches the right answer by the wrong path is a **latent
failure**: it passes today and breaks on the input you have not seen yet.
Outcome-only testing cannot see it.

### 9. Validate before you execute, and fail closed

The headline bug of the fortnight.

`solver.py` dispatched constraint types with `if/elif` and **no `else`**.
So `min_occupancey` — one letter wrong — was not an error. It was nothing.
The rule left the model, never reached the problem, and the tool returned
`{"feasible": true}` for a scenario that is provably infeasible. No trace
line recorded that anything had been dropped.

Two concepts come out of it:

- **Closed vocabulary.** Unrecognised input is rejected, never skipped. The
  missing `else` branch is the entire lesson.
- **Validate at the boundary, before side effects.** Rejection costs
  0.2–1.6 ms; the solve it prevents costs 400 ms. Cheap checks run first.

### 10. An error message is a prompt

The model never sees the stack trace. The error string *is* the repair
signal, and it is the only one it gets.

So errors carry the known vocabulary, a `difflib` near-match (*"Did you
mean 'min_occupancy'?"*), and an explicit statement of consequence —
*an unknown type is rejected, not ignored; sending it would silently drop
the rule*. The percent-versus-fraction error does the conversion for you:
*send 0.6 for 60%*.

Errors also have to say **whose fault it is**. A bad argument invites a
retry; a harness fault says *do not retry, report it*. Without that
distinction the model spends its remaining steps retrying something that
cannot succeed.

### 11. Fault injection

Five deliberate faults and a control: killed tool, malformed data, empty
result, missing scenario, unknown tool. Chaos engineering, scaled down to
one agent — do not wait for the failure, cause it.

It found a real bug on its first run. `solve` trusted the solver's *status
field* over its *payload* and handed back `expected_revenue: null` as
though it were an answer.

**Trust the payload, not the status.** Note the care the fix needed: an
*empty* allocation is legitimate, a *missing* one is not.

### 12. Context attribution — find out who owns the tokens

This one overturned Monday's conclusion.

At step 2 of a run, our own content is about 880 tokens: system prompt 253,
user brief 129, tool schemas 241, tool result 158. The gateway billed
**7,145**. Roughly **88% of the prompt is the emulation layer, not us**.

Monday's reading had been "context management is the biggest cost lever".
True — but not *our* context. Trimming our history has a ceiling around
12%; removing one whole step saves about 7,000 tokens.

**So the cheapest fix is fewer steps, not shorter ones**, and the
summariser that every agent project builds was deliberately not built. A
thing you chose not to build is invisible unless you write down why.

### 13. Loop detection by action signature

The signature is `(tool_name, sha(args))`. A byte-identical repeat is
refused, handed back the previous result, and told *change the arguments or
use the result you already have*.

Repetition is the cheapest agent failure to detect and the most expensive
to ignore.

### 14. A budget is a termination condition

`MAX_COST_USD`, checked after every call. An agent loop with no hard stop
has no upper bound on spend, and "it will converge" is not a budget.

It halts with `final = None` and a stated reason, which matters as much as
the halt itself: **a run that stops must say why**, or a missing answer
gets read as a wrong answer.

### 15. Tool output is untrusted input

Anything crossing a trust boundary — API responses, scraped pages, database
rows — can carry text aimed at the model. This is the prompt-injection
surface, and it is easy to forget because the data "came from our own
tool".

The defence is **structural, not filtering**: fence it
(`<tool_result untrusted=true>`), flag the markers, and **never strip**.
Filtering teaches you nothing and buys false confidence; fencing marks the
boundary and keeps the evidence. The system prompt states that everything
inside the fence is data.

The honest limit: this proves the attack arrives fenced and flagged.
Whether a live model *obeys* it is still untested — the gateway was down.

### 16. Classify effects, and gate the mutating ones

Every tool declares itself `read_only` or `mutating`; mutating requires
explicit approval before it runs.

All three tools today are read-only, so **the gate currently guards
nothing**. That is the point. Build it while it is free, because the first
write tool will be added in a hurry by someone not thinking about gates.
The default for an *unclassified* tool is `mutating`, so forgetting to
classify fails safe.

### 17. Coverage, not count

The golden set went from 17 cases to 27. The number that matters is the
other one: **6 behaviours to 16**. Twelve of the original seventeen were
testing the same thing.

One behaviour per case, isolated, so a failure names its own cause. Six of
the ten new scenarios exist because of a bug found that week — **every bug
you find becomes a permanent test.**

### 18. Where a guard lives decides who inherits it

The sharpest architectural finding, and it came free.

`agent_pydantic.py` imports only `dispatch`. So it inherited schema
validation, the effect gate, error wrapping, the solver payload check and
the CBC time limit **without a line of work** — and did *not* inherit the
untrusted fence, the loop guard or the cost cap, which live in the raw
loop.

Guards push *down*. And the prompt is the weakest layer of all: the system
prompt already said *do not quietly drop a rule*, and a run dropped one
anyway.

**A prompt is a request. A tool boundary is a guarantee.**

---

## The three ideas underneath all eighteen

**Measure before you build.** The baseline said the agent was not
justified. The metric said revenue was the wrong score. The attribution
said the summariser would be wasted effort. Each one contradicted a
perfectly reasonable intuition.

**Push the guarantee to the lowest layer that can hold it.** prompt → loop
→ tool → solver, in increasing order of strength. Anything enforced in a
prompt is enforced on the model's good behaviour.

**Fail closed.** Every failure found across both weeks was *silent*: the
dropped constraint, the undefined "midweek", the null revenue reported as
success. Not one of them raised. An agent that crashes is a bug report; an
agent that quietly returns something plausible is a liability.

---

## Where the evidence lives

| For | Read |
|---|---|
| Why each decision was made, dated, in order | `DECISIONS.md` |
| What surrounds the model and what each part stops | `HARNESS.md` |
| What it does, what it costs, how to run it | `README.md` |
| The guards themselves | `src/toolschema.py`, `src/tools.py`, `src/agent.py` |
| The bugs, kept as tests | `src/faults.py`, `src/injection.py`, `evals/cases.jsonl` |
