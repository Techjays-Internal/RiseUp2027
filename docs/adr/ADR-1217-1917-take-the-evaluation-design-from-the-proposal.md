# ADR-1217-1917: From the decision-theory proposal, take the evaluation design only
**Date:** 2026-12-17  **Status:** Decided

## Context

The proposal `decision_theory_retrieval_v2.pdf` (kept one folder above
the repo) describes a full research build: synthetic paired cases, a
database, compiled memory, tags per mail, an action as output, and five
runs that each add one thing. The repo has real mail, 17 unpaired cases
and no split.

## Decision

Keep real Enron mail and the [evidence brief](ADR-1217-1916-judge-retrieved-context-not-a-reply.md).
Use paired cases, a development split, a single held-out evaluation and
[common ceilings](ADR-1217-2008-shared-budgets-and-costs.md). Run the
same search tools, packer, writer, source snapshot and permissions.

| Arm | Configuration | Comparison |
|---|---|---|
| A | One hybrid search from the trigger | Mail-only reference |
| B | A plus the deterministic memory slice | B vs A measures memory |
| C | B plus a fixed plan of anticipated lookups | C vs B measures planning |
| D | C with replanning and early stopping, no numerical advice | D vs C measures adaptation |
| E | D plus utility advice using Gemma estimates | E vs D measures advice |
| F | E with D3 estimating initial need likelihoods | F vs E measures the estimator change under the shared budget |
| G | E with seeded random likelihoods in the same format | G vs E tests whether informative numbers help |

Freeze C's plan before the first search. For G, record the seed and keep
the same scoring calculation and presentation. Account for the extra
D3 request in F using [ADR-1217-2007](ADR-1217-2007-batch-and-live-evaluation.md).

## Consequences

- Keep related triggers and paired variants in one split. When hiding
  evidence changes the expected result, exclude quoted copies, derived
  facts and index entries too. Verify the remaining record supports the
  revised answer key.
- Measure evidence delivered to the writer separately from claims cited
  in the brief. Report retrieval, selection and writing failures separately.
- Use a deliberately broken retrieval path to check grader sensitivity.
  Keyword-only, vector-only and random advice may legitimately tie or win.
  Report that result without tuning the grader to force a ranking.
- Follow up in [roadmap](../plans/roadmap.md) steps 5–7.
