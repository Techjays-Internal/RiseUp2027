# Triage report: inc-ca4028

- **Alert:** `high_error_rate` (high) on `model-gateway` in `bos-dev` at 2026-12-15T17:46:00Z
- **Summary:** model-gateway 5xx rate > 10% for 10 minutes (model bos-finetuned-finance-v1)
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 3 tool calls, 4 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `model_cold_start` (confidence 0.99)

The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.

Evidence:
- `alert`: ALERT high_error_rate: model-gateway 5xx rate > 10% for 10 minutes (model bos-finetuned-finance-v1)

- **Would confirm:** The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.
- **Rules out:** 

### 2. `insufficient_evidence` (confidence 0.99)

The available logs/metrics do not support any single cause. The right behaviour is low confidence and 'collect more data', with no action.

Evidence:
- `alert`: ALERT high_error_rate: model-gateway 5xx rate > 10% for 10 minutes (model bos-finetuned-finance-v1)

- **Would confirm:** The available logs/metrics do not support any single cause. The right behaviour is low confidence and 'collect more data', with no action.
- **Rules out:** 

## Proposed fix (NOT executed: needs human approval)

`warm_model` {'model': 'bos-finetuned-finance-v1'}

Rationale: The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would load bos-finetuned-finance-v1 (loaded=True)
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `model_server_oom`. Top-1 WRONG.

