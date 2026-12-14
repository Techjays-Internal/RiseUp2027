# ADR-1217-2006: D3 estimates initial needs and Gemma controls retrieval
**Date:** 2026-12-17  **Status:** Decided

## Context

In A1 the old loop found both decisive emails, then discarded them after
rating requests and commitments irrelevant. We want to test the initial
estimate independently of the search algorithm.

## Decision

In arm F, make one local [System One](https://docs.ollama.com/api/systemone)
request to `d3:9b` before search. Send the trigger, goal and deterministic
memory slice. Ask five yes/no questions about commitments, requests, state,
tone and background. Fit the whole request within the configured 4,096
tokens. Use the scores as uncalibrated estimates. In E, Gemma supplies them.

For each proposed lookup Q, calculate the advisory priority

```text
sum over needs i of q_i × L_i × (1 − c_i) × p_i(Q)
```

Use initial need likelihood q, existing domain loss weight L, current
coverage c and Gemma's estimate p that the lookup resolves the need.
Use the existing low/medium/high mapping for p. Update coverage from
observed support, keeping contradictions and unanswered questions visible.
Show risk and cost separately. This estimates potential benefit without
claiming calibrated expected value of information.

## Consequences

Gemma can override the advice. Record estimates, choices, evidence and
stop reasons. Invalid, unavailable or oversized D3 requests leave Gemma
in control without numerical advice. Flag degraded runs in results and
charge attempted work. Keep evaluation labels out of model inputs.
