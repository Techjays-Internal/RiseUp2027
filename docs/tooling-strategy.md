# Why these tools — for the actual project, not just one agent

`docs/framework-choice.md` and `backend/variants/README.md` answer a
narrower question: on 8 eval cases, for one bounded ranking decision, is
LangGraph worth it? Honest answer there: roughly a tie on correctness, a
modest line-count cost. This document answers the question that actually
matters for the product: **is LangGraph (and the rest of this stack) the
right choice for where this project is actually going** — a multi-agent
system, not a single script — per the roadmap in `PRD.md` and the feature
map in memory (`product-feature-map`).

## The project is not "one agent." It's a growing family of agents.

Shipped or in progress, each of these is its own bounded decision an LLM
makes inside deterministic Python scaffolding:

| Agent | Decision shape | Status |
|---|---|---|
| Coverage Agent | rank candidates → recommend / hold | shipped, `backend/app/coverage/graph.py` |
| Swap-vs-train recommendation | for a weak SO×product pairing → swap / train / **both** / neither | next (task #26) |
| Training program designer | documents + target product → curriculum + delivery mode | planned (task #27) |
| Fraud/leakage engine (#12–#14 in the product map) | claim/visit/outlet pattern → flag / clear | W3, per `PRD.md` roadmap |
| Logistics consolidation (#9–#10) | order pattern → merge / hold / reject | W3 |

The 8-case comparison tested the first row only, and it's the simplest
one — two outcomes (recommend/hold), one retry loop. The second row already
has **four** outcomes instead of two, and "both" isn't a branch any of the
three variants in the comparison had to express. That's the real test of
whether a framework holds up, and it's the one the 8-case comparison
couldn't run yet because that agent doesn't exist yet.

## Why LangGraph wins as the outcome space grows, even though it didn't "win" at n=2 outcomes

1. **Branches compound, frameworks don't get to stay invisible forever.**
   A thin custom loop expresses 2 outcomes as one `if`/`else` — fine, and it
   scored equally well in the comparison. It expresses 4 outcomes (swap /
   train / both / neither) as nested conditionals that get harder to read
   and to test in isolation with every outcome added. A LangGraph node per
   outcome stays equally readable at 2 outcomes or 6 — the comparison
   undersold this because it only measured the 2-outcome case.

2. **One pattern, reused across every agent, instead of reinvented per agent.**
   The Coverage Agent's shape — `load_context → bounded LLM call → validate
   → retry-or-fallback → decide → report` — is the shape the swap-vs-train
   agent and the training designer will reuse almost unchanged. Picking a
   different framework per agent (thin loop here, PydanticAI there) means
   re-deriving retry/fallback/observability conventions every time instead
   of amortizing one investment across the whole roadmap. The
   **devops-agent** (`devops-agent/graph.py`) already reused this exact
   `StateGraph` pattern for a completely unrelated domain (infra audits,
   not SO ranking) — that's the amortization paying off in practice, not
   just in theory, one agent after the shipped one.

3. **Observability scales with the number of agents, and LangGraph gives it
   for free.** `LANGCHAIN_TRACING_V2=true` (wired in `backend/.env.example`
   this session) instruments every `StateGraph` with zero code changes. With
   one agent, a trace is a nice-to-have. With five agents calling each other
   or running concurrently, being able to see — in one tool, one trace
   format — which node fired, which edge routed where, and how many retries
   happened, is the difference between debugging a system and debugging five
   unrelated scripts that happen to share a repo. A thin loop or PydanticAI
   gives you none of this structurally; you'd hand-roll logging per agent,
   the same cost-not-amortized problem as point 2.

4. **Human-in-the-loop is a first-class LangGraph primitive, and this
   project already needs it twice.** The devops-agent's `process_one` node
   pauses for a real terminal answer (fix/explain/skip/quit) using a
   hand-rolled `input()` call — that's exactly what LangGraph's native
   `interrupt()` formalizes, with resumability (checkpointing) included. The
   training program designer will need the same shape: draft a curriculum,
   show the manager, wait for approval/edits, continue. Two agents
   independently needing "pause, ask a human, resume" is a pattern, not a
   coincidence — and it's a pattern LangGraph is built for natively, not
   something PydanticAI or a thin loop have an answer to at all.

5. **Sub-graphs compose; a pile of thin loops does not.** The training
   designer's real shape is closer to retrieve → draft → validate →
   (maybe loop back on bad curriculum) → done — itself a small graph. In
   LangGraph that's a node that *is* a graph, nested cleanly. In a thin-loop
   world, that nesting is another bespoke function with its own bespoke
   retry logic, diverging further from the Coverage Agent's conventions
   every time a new agent is added.

## What stays honest from the empirical comparison

None of this means LangGraph is free. The 199-vs-81-line gap in
`backend/variants/README.md` is real, and it's real *because* of the
node/edge ceremony that only pays off once there's more than one or two
branches. For a true one-shot bounded call — ask the model one question,
act on the answer, no retry, no hold — a thin loop remains the right
call, and reaching for LangGraph there would be exactly the "extra
frameworks earn nothing" failure mode the rubric penalizes. The Coverage
Agent *does* have retry + hold, which is why it crossed that line; a
genuinely trivial future agent might not, and should say so plainly rather
than default to LangGraph out of habit.

## The rest of the stack, briefly, same logic

- **OpenAI (`gpt-4o-mini`) now, swappable later** — one model class
  (`reasoning`) behind one setting (`OPENAI_MODEL`), so moving to a
  self-hosted model for the W2 LLMOps deliverable is a config change across
  every agent at once, not a per-agent migration.
- **LangSmith for tracing** — free with LangGraph (point 3 above); the
  alternative (Langfuse, or hand-rolled logging) would be a second
  dependency to learn and wire per agent, with no graph-shaped view to
  show for it.
- **The custom eval harness (`backend/evals/`), not a hosted eval product
  yet** — deliberately: it already does what this project needs (mocked
  determinism, offline-safe, per-case pass/fail), and a hosted framework's
  main advantages (shared UI, LLM-as-judge on rationale quality, see
  `backend/variants/README.md`'s closing note) matter more once there are
  several agents' evals to compare side by side than they do for one.

**In one line: the right-fit argument for LangGraph isn't "it won the
8-case test" — it tied. It's that this project is visibly becoming a
multi-agent system per its own roadmap, and LangGraph is the one piece of
infrastructure that gets more valuable, not less, as agent #2 through #5
get built — which the devops-agent already demonstrated by reusing it
before agent #2 of the *core product* even existed.**
