# ADR-1217-1916: A run is judged on the context it retrieved, not on a reply
**Date:** 2026-12-17  **Status:** Decided

## Context

The proposal `decision_theory_retrieval_v2.pdf` (kept one folder above
the repo) has the agent recommend an action and draft a reply, and judges
the action. [`DECISIONS.md`](../../DECISIONS.md) (2026-12-04) chose an
evidence brief, so that "did it find the right evidence?" stays apart
from "did it write well?".

## Decision

That choice stands. The owner: "we don't need end response for email,
just whether we retrieved the right context."

## Consequences

- The headline measure is whether the mail that matters reached the
  writer. Code can check it, without a judge.
- The proposal's action measures (unsupported promises, needless
  deferrals) are not available.
- Whether a claim in the brief is worded right still needs a judge.
- Follow-up: the context check in [roadmap](../plans/roadmap.md) step 2.
