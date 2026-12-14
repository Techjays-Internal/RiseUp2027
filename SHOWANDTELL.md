# Show & Tell entry — Sat 5 Dec

Saranya C P · Engineering track · StaySmart AI

---

**1. Framework Used**

`Other — Pydantic AI` (after a hand-rolled raw loop, kept and still runnable as the control)

Week 1's theme is agent frameworks, so I built the loop by hand first and only
then adopted a framework, to make the choice against felt friction rather than
documentation. Both run the identical agent behind one `run(scenario_id)`
contract, so the eval harness scores them side by side. Shortlisted LangGraph
(graph machinery too heavy for four steps) and the OpenAI Agents SDK (leans on
native function calling and `strict` schemas — SubAPI emulates the first and
rejects the second).

**2. Real-Time Use Case & Architecture**

- **Use case.** A hotel revenue manager states discount rules in prose — "corporate
  is contractual, leave it alone", "nothing deeper than 35% off, ever", "we need
  60% occupancy Monday to Thursday or the restaurant loses money". The agent
  translates them into a formal constraint set, checks satisfiability, and when
  the rules contradict each other, names the conflicting rule and says which one
  would have to be relaxed and why. It does **not** allocate — a MILP does that.
- **Architecture.** Prose → LLM extraction → three tools (`get_scenario_data`,
  `validate_constraints`, `solve`) over a PuLP/CBC MILP → loop on infeasibility.
  Model access via SubAPI. Graded against planted-ground-truth scenarios whose
  answer keys are validated by the solver before the scenario is written.

**3. What's Working + Latency / Guardrail Lessons**

Working: 17 synthetic scenarios, the agent is 12/12 on feasibility at the edge
and 1.000 strict F1 on constraint extraction, with per-step traces for every run.

Three lessons, all of them things that went against me:

- **The baseline nearly killed the project, then justified it.** One model call
  with no tools matches the agent *exactly* on constraint extraction — 1.000 F1
  both — at a ninth of the tokens. The agent only earns its place on hard
  feasibility calls. On 12 near-miss scenarios the baseline scores 0.50, and that
  0.50 is not a coin flip: it is right on 6/6 feasible and wrong on 6/6
  infeasible, i.e. it answers "feasible" unconditionally. Asked whether a 59%
  occupancy floor is reachable, a model agrees rather than checks.
- **A prompt is not a guardrail.** The system prompt says "do not quietly drop a
  rule". I caught a run where the agent was told which rule conflicted, then
  re-validated with that rule removed, got `feasible: true`, and produced a
  confident allocation for an unsolvable problem. Intermittent, invisible in the
  output, and caught only because the grader labels failure modes instead of
  averaging an F1. The fix has to be in the tool layer, not the prompt.
- **Latency and cost.** 35–60s and ~35k tokens per agent run against ~3.5k for
  the single call, because history is resent every step and neither my loop nor
  Pydantic AI trims it by default. The fix follows from the first lesson: extract
  with one call, always solve (free — it is a CBC run, not a model call), and
  enter the loop *only* on infeasibility. Projected ~160k against the current
  343k on the same set, with the 12/12 record intact.

**4. Where I Need Help / Blockers**

- **Blocker:** my GitHub account `SaranyaCP-GitHub` has no access to
  `Techjays-Internal/RiseUp2027` — `bootcamp-submit check` is green on everything
  else. Need a facilitator to grant write access before 23:59.
- Enforcing "never silently relax a constraint" — tool-layer refusal vs. a
  separate validator pass. Has anyone made the tool layer the guardrail?
- History trimming / summarisation that survives tool-call turns. What are people
  doing beyond "resend everything"?
- SubAPI's emulated tool calling: nested Pydantic schemas worked fine for me,
  which surprised me. Has anyone found where it breaks?

**5. Fallback**

`python src/replay.py evals/example-traces/infeasible-raw-loop-S003.jsonl --budget 100`

Replays a real recorded run — same steps, tool arguments, tokens and latencies —
with no model calls and no network, so a rate limit during the slot costs
nothing. Three traces saved: the feasible path, the infeasibility path, and the
silent-relaxation failure. Screen recording to be captured from this.
