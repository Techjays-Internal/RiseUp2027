# INC-10: ModelLatencyP95High on vllm (staging)

> p95 latency for model ft is 2.9 s for 15 minutes (alert at 1.5 s).

**Agent summary:** At 05:12Z, incoming gateway request volume surged ~17x from ~850 to over 14,800 requests per 5 minutes. This saturated vLLM capacity, driving GPU KV cache usage to 98.9% and causing up to 52 queued waiting requests, pushing p95 latency from 0.4s to 2.9s.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `capacity_saturation`: A ~17x surge in traffic to the gateway overwhelmed vLLM model serving capacity, causing request queuing and KV cache saturation. | 0.95 | `alert`, `metric:gateway_requests_per_5m`, `metric:vllm_waiting_requests`, `metric:gpu_kv_cache_pct`, `metric:vllm_p95_latency_s`, `log:vllm:26`, `log:vllm:28` | Incoming gateway request volume remains saturated (~14,800 requests/5m) causing vLLM to queue waiting requests and fill GPU KV cache. | Latency and queuing remain high after gateway traffic drops back to baseline (~800 requests/5m). |
| 2 | `bad_model_adapter`: The adapter deployed in d-431 could be performing worse or consuming more compute per token. | 0.05 | `deploy:d-431`, `log:vllm:6` | Latency remains high at baseline request rates (~800 requests/5m). | Model latency was stable at ~0.4s for over two hours after deploy d-431 until the traffic spike at 05:12Z. |

**Suggested runbook:** `escalate` {} — Capacity saturation requires infrastructure scale-out or rate limiting upstream traffic, which requires human engineering intervention.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `capacity_saturation`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v2/INC-10.jsonl` · 10 tool calls
