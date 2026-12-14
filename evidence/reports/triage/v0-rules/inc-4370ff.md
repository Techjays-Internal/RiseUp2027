# Triage report: inc-4370ff

- **Alert:** `high_latency` (medium) on `model-gateway` in `bos-dev` at 2026-12-18T08:07:00Z
- **Summary:** model-gateway p95 latency > 5s for 10 minutes; some callers receive 429
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `client_retry_storm` (confidence 0.60)

One caller is hammering the gateway with retries (buggy retry loop), exhausting the rate limit and slowing everyone else.

Evidence:
- `metric:gateway_requests_per_min{caller=svc-brain-worker}`: metric:gateway_requests_per_min{caller=svc-brain-worker}: first=20 last=1800.0 max=1800.0 (req/min)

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

