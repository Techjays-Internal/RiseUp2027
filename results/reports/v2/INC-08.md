# INC-08: GatewayErrors on litellm (staging)

> 12% of the Brain key's requests return HTTP 429 for 20 minutes.

**Agent summary:** After salesops-reader was restarted following an IMAP outage fix, it fetched 1,840 backlogged emails. Processing this backlog caused brain's LLM request traffic to surge to ~73 rpm, exceeding LiteLLM's 60 rpm rate limit for the brain API key and resulting in a 12% HTTP 429 error rate.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `rate_limit_traffic_surge`: Following the fix of an upstream IMAP outage, salesops-reader fetched a backlog of 1,840 emails, causing brain's request rate to LiteLLM to surge from ~15 rpm to >70 rpm, exceeding LiteLLM's configured 60 rpm rate limit for the brain key. | 0.95 | `alert`, `log:salesops-reader:1`, `log:brain:19`, `log:litellm:24`, `log:litellm:27`, `log:brain:27`, `metric:brain_key_requests_per_min`, `metric:gateway_429_ratio_brain` | Gateway key rate limit logs show throttling while request volume from brain exceeds 60 rpm due to backlog processing. | Brain request volume stays below the 60 rpm limit or 429s are caused by downstream provider failures. |
| 2 | `capacity_saturation`: vLLM backend capacity is saturated, causing requests to queue or time out. | 0.05 | `metric:vllm_waiting_requests`, `metric:vllm_p95_latency_s` | vLLM waiting requests rise above zero or P95 latency spikes under heavy load. | vLLM waiting requests remain at 0 and P95 latency remains flat around 0.41s while errors are strictly 429 rate limits at LiteLLM. |

**Suggested runbook:** `raise_key_rate_limit` {"key_alias": "brain", "rpm": 120} — Temporarily raising the brain key rate limit from 60 rpm to 120 rpm will allow brain to process the email backlog without triggering HTTP 429 throttles at the LiteLLM gateway.

**Gate:** proposal `p-bfdc69f4` accepted; dry run passed; would run `POST /key/update brain rpm_limit=120`; waiting for human approval (not executed)

**Scored against truth:** true cause `rate_limit_traffic_surge`, top-1 ✅, top-3 ✅, runbook ✅ (expected `raise_key_rate_limit`), evidence grounded ✅

Trace: `results/traces/v2/INC-08.jsonl` · 13 tool calls
