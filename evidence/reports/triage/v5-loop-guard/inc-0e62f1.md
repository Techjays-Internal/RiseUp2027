# Triage report: inc-0e62f1

- **Alert:** `high_latency` (medium) on `model-gateway` in `bos-dev` at 2026-12-16T15:41:00Z
- **Summary:** model-gateway p95 latency > 5s for 10 minutes; some callers receive 429
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 3 tool calls, 4 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `model_cold_start` (confidence 0.90)

The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.

Evidence:
- `alert`: ALERT high_latency: model-gateway p95 latency > 5s for 10 minutes; some callers receive 429

- **Would confirm:** The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.
- **Rules out:** 

## Proposed fix (NOT executed: needs human approval)

`warm_model` {'model': 'bos-base-qwen'}

Rationale: Warm the model into memory to reduce the load penalty on the first request.

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would load bos-base-qwen (loaded=False)
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `client_retry_storm`. Top-1 WRONG.

