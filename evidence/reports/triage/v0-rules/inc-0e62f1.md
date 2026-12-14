# Triage report: inc-0e62f1

- **Alert:** `high_latency` (medium) on `model-gateway` in `bos-dev` at 2026-12-16T15:41:00Z
- **Summary:** model-gateway p95 latency > 5s for 10 minutes; some callers receive 429
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `client_retry_storm` (confidence 0.80)

One caller is hammering the gateway with retries (buggy retry loop), exhausting the rate limit and slowing everyone else.

Evidence:
- `metric:gateway_requests_per_min{caller=svc-brain-worker}`: metric:gateway_requests_per_min{caller=svc-brain-worker}: first=20 last=1800.0 max=1800.0 (req/min)
- `log:model-gateway:28`: 2026-12-16T15:35:00Z WARN  rate limit exceeded model=bos-base-qwen caller=svc-brain-worker (429)
- `log:model-gateway:29`: 2026-12-16T15:37:00Z WARN  rate limit exceeded model=bos-base-qwen caller=svc-brain-worker (429)

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:16`: 2026-12-16T15:07:29Z INFO  token valid, expires in 38m
- `log:mail-poller:17`: 2026-12-16T15:11:38Z INFO  token valid, expires in 38m
- `log:mail-poller:19`: 2026-12-16T15:26:40Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`throttle_caller` {'caller': 'svc-brain-worker', 'rpm': 20}

Rationale: top hypothesis client_retry_storm

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would set svc-brain-worker limit 600 -> 20 rpm
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `client_retry_storm`. Top-1 CORRECT.

