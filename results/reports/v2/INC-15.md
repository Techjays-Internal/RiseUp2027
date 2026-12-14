# INC-15: ModelLatencyP95High on vllm (staging)

> p95 latency for model ft is 1.9 s for 20 minutes (alert at 1.5 s); base is normal.

**Agent summary:** Model latency for adapter 'ft' spiked to 1.9s following the deployment of new LoRA adapter version f02b77c1d9e3 at 05:33 UTC (deploy d-470). Completion token lengths increased significantly and invalid response ratio reached 42%, while the base model latency remained normal. We recommend rolling back deploy d-470 to restore the previous adapter.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `bad_model_adapter`: The newly deployed LoRA adapter version f02b77c1d9e3 (deploy d-470) causes model ft to generate longer completions hitting max token limits, driving up p95 latency to ~1.9s and invalid response ratio to 42%. | 0.95 | `alert`, `deploy:d-470`, `log:vllm:23`, `log:litellm:25`, `metric:vllm_p95_latency_s_ft`, `metric:ft_mean_completion_tokens`, `metric:ft_invalid_answer_ratio` | Rolling back deploy d-470 restores p95 latency below 0.5s and reduces ft_invalid_answer_ratio back to ~1%. | High latency and elevated invalid answer ratio persist on model ft after rolling back to the previous adapter version. |
| 2 | `capacity_saturation`: Request queueing or capacity saturation causing elevated latency across model endpoints. | 0.05 | `alert`, `metric:vllm_p95_latency_s_base`, `metric:vllm_waiting_requests`, `metric:gateway_requests_per_5m` | vllm_waiting_requests increases and base model latency also spikes under high load. | vllm_p95_latency_s_base remains flat at ~0.34s, vllm_waiting_requests is 0, and total gateway traffic rate is stable. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-470"} — Rolling back deploy d-470 will restore the previous known-good adapter version for model ft, resolving the latency regression and invalid response rate.

**Gate:** proposal `p-e9dacfd9` accepted; dry run passed; would run `deploy/rollback.sh d-470`; waiting for human approval (not executed)

**Scored against truth:** true cause `bad_model_adapter`, top-1 ✅, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v2/INC-15.jsonl` · 12 tool calls
