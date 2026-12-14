# INC-10: ModelLatencyP95High on vllm (staging)

> p95 latency for model ft is 2.9 s for 15 minutes (alert at 1.5 s).

**Agent summary:** Model latency alert fired due to vLLM capacity saturation following a 15x traffic surge at 05:12Z (gateway requests jumped from ~897/5m to ~14.9k/5m). GPU KV cache hit ~98% and request queues built up to ~49 waiting requests, increasing p95 latency to ~2.9s. Escalating to human on-call to evaluate traffic sources or adjust capacity.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `capacity_saturation`: Request volume to the gateway surged ~15x from ~897 req/5m to ~14,907 req/5m starting at 05:12Z, exceeding vLLM serving capacity. This caused GPU KV cache usage to reach ~98% and queued requests to rise to ~49, increasing p95 latency to ~2.9s. | 0.95 | `alert`, `metric:gateway_requests_per_5m`, `metric:vllm_waiting_requests`, `metric:gpu_kv_cache_pct`, `metric:vllm_p95_latency_s`, `log:vllm:26`, `log:vllm:28` | GPU KV cache usage remains near saturation (~98%) and queue depth stays elevated while request volume remains at peak levels (~14.8k req/5m). | Request volume returns to baseline (~800 req/5m) while p95 latency remains high. |
| 2 | `bad_model_adapter`: The LoRA adapter deployed at 03:07Z (deploy d-431) could be less performant under load. | 0.05 | `deploy:d-431`, `log:vllm:6` | p95 model latency remains high after request volume drops back to baseline levels. | Metrics show p95 latency was low (~0.4s) for over 2 hours post-deploy until the traffic surge at 05:12Z. |

**Suggested runbook:** `escalate`  — No automated runbook exists to scale vLLM GPU capacity or shape incoming traffic. Handing off to human operator to evaluate traffic surge legitimacy or scale model serving infrastructure.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `capacity_saturation`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v1/INC-10.jsonl` · 10 tool calls
