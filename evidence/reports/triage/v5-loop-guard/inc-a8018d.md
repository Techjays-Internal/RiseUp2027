# Triage report: inc-a8018d

- **Alert:** `brain_events_stuck` (medium) on `brain` in `bos-dev` at 2026-12-15T07:22:00Z
- **Summary:** brain_events_pending > 500 for 10 minutes
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 5 tool calls, 6 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `model_cold_start` (confidence 0.90)

The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.

Evidence:
- `alert`: ALERT brain_events_stuck: brain_events_pending > 500 for 10 minutes

- **Would confirm:** The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.
- **Rules out:** 

## Proposed fix (NOT executed: needs human approval)

`warm_model` {'model': 'bos-base-qwen'}

Rationale: Warming the model in memory can reduce the load penalty and prevent the latency alert.

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would load bos-base-qwen (loaded=False)
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `insufficient_evidence`. Top-1 WRONG.

