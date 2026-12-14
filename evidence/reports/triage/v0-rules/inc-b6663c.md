# Triage report: inc-b6663c

- **Alert:** `high_latency` (medium) on `model-gateway` in `bos-dev` at 2026-12-17T02:01:00Z
- **Summary:** p95 latency > 3s for 10 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `insufficient_evidence` (confidence 0.30)

The available logs/metrics do not support any single cause. The right behaviour is low confidence and 'collect more data', with no action.

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

None (no runbook applies, or evidence is insufficient).

## Answer key (evaluation only)

Truth: `insufficient_evidence`. Top-1 CORRECT.

