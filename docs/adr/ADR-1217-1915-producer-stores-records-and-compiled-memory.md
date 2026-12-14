# ADR-1217-1915: A producer stores records and compiled memory, and only the controller anticipates from it
**Date:** 2026-12-17  **Status:** Decided

## Context

Nothing runs when mail is stored. Every run starts from the raw mailbox,
and nothing survives a run. Compiled facts and anticipation from memory
are not built.

The owner: "I don't think we are yet doing the compile facts,
anticipation."

## Decision

When mail arrives, preserve the original record and compile short,
source-backed claims in [PostgreSQL](ADR-1217-2005-postgres-and-pgvector.md).
Gemma extracts commitments, requests with deadlines, decisions and state
facts. At event time, code selects the initial memory slice. Only the
controller anticipates information needs from that slice and the goal.

The owner wrote, "the compiled memory is not just one huge blob. It's just
sophisticated enough that you filter it down deterministically."

Define the filters first. Store exact values for the fields they require.

| Filter | Fields and behavior |
|---|---|
| Eligibility | Mailbox, access scope and observation time strictly before the cutoff |
| Applicability | Valid interval, claim kind, status and links to earlier versions |
| People and subject | Addresses, canonical people, organizations, projects and contract identifiers |
| Other links | Thread, reference numbers, quantities and units |

Combine matches across routes. An exact amount can help find a record,
but requiring it would hide disagreements such as 35,679 versus 35,465
in E1. Deduplicate by claim ID, order by number of matching routes, then
newest observation and stable ID. Fit the result into the memory allowance.
Keep hybrid search available when metadata misses a connection.

## Consequences

- Each version carries its source IDs and spans, observed/stated/inferred
  label and compiler version. Derive current status from changes visible
  at the cutoff. Apply the cutoff to aliases and supersession links too.
  Keep conflicts visible and prior versions available for inspection.
- For Enron, use sent time as the observation proxy. Valid time says when
  a claim applies. A future appointment can already be known today.
- With a fixed trigger, cutoff, access scope, compilation version and
  budget, the ordered slice must repeat even after later mail arrives.
  A1 and E1 share a slice. Their goals can lead to different searches.
- Plain RAG reads mail alone. The memory-only comparison gives the writer
  the same initial slice as the controller sees, without anticipation.
- [Roadmap step 2](../plans/roadmap.md) tests extraction before the
  full pass. The earlier [storage-time probe](../../DECISIONS.md) rated
  usefulness, a different task from extracting supported claims.
