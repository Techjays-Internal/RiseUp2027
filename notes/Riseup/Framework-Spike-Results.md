---
tags: [rise-up-2027, standup-copilot, decision]
created: 2026-12-01
updated: 2026-12-01
---

# Framework Spike Results

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · [[Work-Log]] · [[Project-Docs/DECISIONS|DECISIONS]]

Stage 2 of [[Standup-Copilot-Project-Plan|Standup Copilot]]: the hand-rolled raw loop compared with two ~25-minute spikes (LangGraph, OpenAI Agents SDK), all behind the same `AgentEngine` interface and run against [[SubAPI-Setup-and-Guide|SubAPI]]. Full table with sources: the "Stage 2 — framework spikes" section of [[Project-Docs/DECISIONS|DECISIONS]].

**Decision (2026-12-01): LangGraph**, chosen by the user at the check-in. The raw loop stays as `--engine raw`, the baseline. Stage 3 builds `--engine langgraph` behind the same `AgentEngine` contract and closes the parity gaps first.

Both spikes were live-tested on happy paths only (ex01, ex04): validation retry, transport error, `max_steps` and invalid-JSON args were not exercised live, and the SDK's `output_type` was not tried.

## Comparison

| Engine | Works via SubAPI | Lines of code | `AgentEngine` fit | Validation fit | Trace fit | Week 2 fit | Week 3 fit | Notes |
|---|---|---|---|---|---|---|---|---|
| Raw loop | 5/5 examples; error path checked live | 258 (full parity) | Reference; passes contract suite (native + text); specific malformed-response label | Hand-built, unit-tested, echo sanitising | Full | All hand-built; we own the loop | Config-only; text-mode fallback | Fewest deps |
| LangGraph | ex01, ex04 pass (happy paths only); no workaround on those runs | 153 now; ~210–240 at parity | Synchronous; no `_normalise`, so malformed responses → generic `model unavailable`; contract suite not run | Custom tool node, submit-last kept; checked offline only; no echo sanitising; non-dict args unverified live | Good (no raw arg strings) | Checkpointer, interrupts, RetryPolicy: not exercised | Config-only; no text-mode fallback | Heavier deps; graph harder to read top to bottom |
| Agents SDK | ex01, ex04 pass (happy paths only); no workaround on those runs | 145 now; ~190–220 at parity | Async bridge: never-raise breaks only inside a running event loop (CLI is sync); no `_normalise`; tool errors mislabelled (latent: `Toolbox.execute` never raises); contract suite not run | Custom stop function + closure state; batch gaps (no submit-last, tools run after accepted submit); no echo sanitising | Fits via hooks; input logged as count only; built-in tracing off (no OpenAI key) | Guardrails, handoffs, sessions, tracing: not exercised | Config-only; no text-mode fallback | Nudge re-run unverified live |

Token and latency numbers are single runs with large gateway-side variance (2x first-call gap on near-identical requests), so they are not used to rank engines. Model-call counts matched (2 per example on ex01 and ex04).

## Weeks 2–3

- **Raw loop:** full control; every harness item (retries, loop detection, cost caps, context trimming, write confirmation) is hand-built into a loop we already own. Traces already complete for trajectory checks; text mode helps a model swap.
- **LangGraph:** checkpointer, interrupts, `RetryPolicy`, a drawable graph (not exercised). Interrupts matter little: writes happen in `ProcessTranscript`, outside the engine.
- **Agents SDK:** guardrails, handoffs, sessions, tracing (not exercised; tracing needs an OpenAI key). Batch-execution gaps need fixing first.

## Recommendation

On the table alone the raw loop is the most complete, best-tested engine with the fewest dependencies, and the frameworks tie with it on size at parity, so the table favours raw or is at best a tie. LangGraph over the Agents SDK is evidence-based: they share the same parity gaps, but the SDK adds batch-execution gaps (its async issue only bites inside a running event loop).

**Recommendation: LangGraph**, but choosing it over raw rests on the bootcamp's Week 1 expectation of a framework rebuild with a reasoned choice and on Week 2 features nobody exercised, not on the table. The raw loop stays as `--engine raw` as the measured baseline.

**Alternative: keep the raw loop** if the bootcamp accepts it as the Week 1 choice; the measured evidence supports it.

Related: [[Engineering-3-Week-Playbook]], [[Project-Docs/2026-12-01-standup-copilot-week1-design|Week 1 design]].
