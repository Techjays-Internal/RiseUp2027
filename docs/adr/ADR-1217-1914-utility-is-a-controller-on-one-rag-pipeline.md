# ADR-1217-1914: Utility is a controller on one RAG pipeline
**Date:** 2026-12-17  **Status:** Decided

## Context

The repo compared two agents: a baseline whose model searches with two
tools, and a utility agent with its own lookups, its own scoring and its
own budgets. They differ in how they search and in how much they read, so
the gap between them (8 and 6 of 12 on 2026-12-05) says nothing certain
about the utility idea.

The owner: "I think the comparison is wrong. RAG vs utility retrieval.
Utility is a controller layer, not completely new retrieval mechanism."

## Decision

Use one hybrid search service, evidence packer and brief writer. Plain
RAG runs one search from the trigger. With the controller enabled, Gemma
anticipates missing information, chooses what to look up and keep, and
decides when to stop. Code validates requests and enforces limits.

Before spending a lookup, show the model what it might resolve and the
estimated benefit. After each result, update coverage and reconsider the
remaining checks. Scores are advice. A low score cannot by itself exclude
a source or force a stop. See [ADR-1217-2006](ADR-1217-2006-decision-model-advice.md).

## Consequences

- Keep both original agents runnable for historical comparison. The old
  8/12 and 6/12 results describe those implementations.
- The full comparison measures the combined effect of several changes.
  Use the [controlled comparisons](ADR-1217-1917-take-the-evaluation-design-from-the-proposal.md)
  to separate memory, planning, adaptation and numerical advice.
- This revises the four-system comparison and standalone utility agent
  described in [DECISIONS.md](../../DECISIONS.md) on December 4 and 5.
- Follow up in [roadmap](../plans/roadmap.md) steps 1–3 and 8.
