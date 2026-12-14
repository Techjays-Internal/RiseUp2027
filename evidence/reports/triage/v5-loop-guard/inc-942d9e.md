# Triage report: inc-942d9e

- **Alert:** `brain_events_stuck` (high) on `brain` in `bos-dev` at 2026-12-15T16:53:00Z
- **Summary:** brain_events_pending growing; processed/min < 10 for 15 minutes
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 3 tool calls, 4 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `model_cold_start` (confidence 0.90)

The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.

Evidence:
- `alert`: ALERT brain_events_stuck: brain_events_pending growing; processed/min < 10 for 15 minutes

- **Would confirm:** The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.
- **Rules out:** 

### 2. `insufficient_evidence` (confidence 0.70)

The available logs/metrics do not support any single cause. The right behaviour is low confidence and 'collect more data', with no action.

Evidence:
- `alert`: ALERT brain_events_stuck: brain_events_pending growing; processed/min < 10 for 15 minutes

- **Would confirm:** The available logs/metrics do not support any single cause. The right behaviour is low confidence and 'collect more data', with no action.
- **Rules out:** 

## Proposed fix (NOT executed: needs human approval)

`warm_model` {'model': 'bos-base-qwen'}

Rationale: The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would load bos-base-qwen (loaded=False)
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `upstream_quota_exhausted`. Top-1 WRONG.

