# INC-15: ModelLatencyP95High on vllm (staging)

> p95 latency for model ft is 1.9 s for 20 minutes (alert at 1.5 s); base is normal.

**Agent summary:** Incident INC-15 fired due to high p95 latency on model ft (1.9s vs 0.4s baseline). Deploy d-470 loaded a new LoRA adapter f02b77c1d9e3 at 05:33Z, which degraded completion quality (invalid answer ratio rose to 42%, completion tokens hit max length of 16), while base model latency and queue length remained normal. Rolling back deploy d-470 is recommended.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `bad_model_adapter`: Deploy d-470 loaded a new ft LoRA adapter version (f02b77c1d9e3). Immediately following deployment at 05:33Z, p95 latency for model ft jumped from 0.4s to ~1.9s, invalid answer ratio spiked to 42%, and mean completion tokens jumped from 4.5 to 16 due to responses hitting finish_reason=length. Base model latency remained unaffected. | 0.95 | `alert`, `deploy:d-470`, `log:vllm:23`, `log:litellm:25`, `metric:vllm_p95_latency_s_ft`, `metric:vllm_p95_latency_s_base`, `metric:ft_invalid_answer_ratio`, `metric:ft_mean_completion_tokens` | Rolling back deploy d-470 restores model ft p95 latency to baseline (~0.4s) and lowers completion token lengths and invalid answer ratio. | Reverting to the previous LoRA adapter version does not improve ft latency or completion quality. |
| 2 | `capacity_saturation`: Increased generation token count per request saturated generation throughput on the vLLM server. | 0.05 | `alert`, `metric:vllm_p95_latency_s_ft`, `metric:vllm_waiting_requests` | Increasing GPU compute or batch capacity lowers ft latency without changing the adapter version. | vllm_waiting_requests remains at 0 and request rates are unchanged while base model latency is normal. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-470"} — Rolling back deploy d-470 will unload adapter version f02b77c1d9e3 and restore the previous stable ft adapter version, bringing latency and completion token length back to normal levels.

**Gate:** proposal `p-4ccce6c2` accepted; dry run passed; would run `deploy/rollback.sh d-470`; waiting for human approval (not executed)

**Scored against truth:** true cause `bad_model_adapter`, top-1 ✅, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v1/INC-15.jsonl` · 12 tool calls
