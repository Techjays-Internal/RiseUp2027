# ADR-1217-2008: Shared resource ceilings and cost accounting
**Date:** 2026-12-17  **Status:** Decided

## Context

The original agents had different reading and lookup limits. A comparison
needs common ceilings and a record of actual consumption.

## Decision

| Resource | Initial ceiling per event |
|---|---:|
| Retrieval requests | 4 |
| Evidence tokens including compiled memory | 2,000 |
| Decision and generative model requests including D3 and writer | 6 |
| Total model tokens, input plus output | 30,000 |
| Elapsed time | 120 seconds |

Count one hybrid query as one lookup. Trace both search paths and query
embedding work. Count the deterministic memory read as initial context,
record its cost and include its contents in the evidence budget. Reserve
capacity for the writer and guard each model's context separately.
Count retries against the corresponding limits. Tune only on development
cases and freeze the settings before held-out evaluation.

## Consequences

Trace attempts, usage, latency and estimated charges per step and run.
Support configurable rates and a monetary cap. Report local compute via
calls, tokens and time even when API charges are zero. Report ingestion
and grading costs separately. Stop cleanly with the reason and unresolved
gaps when a limit prevents the next operation.
