# Triage report: inc-9453bc

- **Alert:** `high_latency` (medium) on `model-gateway` in `bos-dev` at 2026-12-15T22:25:00Z
- **Summary:** model-gateway p95 latency > 5s (model bos-base-qwen)
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `model_cold_start` (confidence 0.80)

The model was unloaded after idling; the first requests pay a load penalty and exceed the latency alert.

Evidence:
- `metric:gateway_requests_per_min{caller=svc-brain-worker}`: metric:gateway_requests_per_min{caller=svc-brain-worker}: first=16.1554 last=20.5878 max=23.6144 (req/min)
- `log:ollama:10`: 2026-12-15T22:10:42Z INFO  loading model qwen2.5:0.5b into memory (unloaded after 5m idle)
- `log:ollama:11`: 2026-12-15T22:11:06Z INFO  llama runner started in 9.8s

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:10`: 2026-12-15T22:02:53Z INFO  token valid, expires in 38m
- `log:mail-poller:11`: 2026-12-15T22:17:56Z INFO  token valid, expires in 38m
- `log:mail-poller:12`: 2026-12-15T22:18:18Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`warm_model` {'model': 'bos-base-qwen'}

Rationale: top hypothesis model_cold_start

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would load bos-base-qwen (loaded=False)
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `model_cold_start`. Top-1 CORRECT.

