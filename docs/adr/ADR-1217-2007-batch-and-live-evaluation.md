# ADR-1217-2007: Batch D3 evaluation and measure live latency separately
**Date:** 2026-12-17  **Status:** Decided

## Context

On December 17 a synthetic D3 request took 55.4 seconds cold and 0.37
seconds warm. Ollama reported 19% CPU and 81% GPU placement. These two
measurements establish feasibility only. Switching models for every case
could dominate repeated evaluations.

## Decision

For each repetition, batch the D3 phase across cases before running Gemma.
Issue one separate request per case. Bind each result to the case input,
cutoff, visible memory digest, prompt, model version and repetition.
Evaluate held-out inputs only during the final run.

## Consequences

Charge each logical run its own D3 request, tokens and elapsed inference
time. Preserve batch wall time and startup measurements. Report separate
live end-to-end replays including model loading and switching, identifying
cold and warm starts. Never present batched timing as interactive latency.
