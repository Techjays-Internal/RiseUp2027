# INC-06: ModelBackendDown on vllm (staging)

> Gateway reports 100% errors for models base and ft; vLLM health check failing.

**Agent summary:** Deploy d-433 updated vLLM settings (max_model_len to 32768 and gpu_memory_utilization to 0.98), causing PyTorch CUDA Out Of Memory errors during vLLM engine initialization. Consequently, vLLM crashed and LiteLLM gateway reports 100% errors for models base and ft. Rolling back deploy d-433 is recommended to restore model serving.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `vllm_oom_config`: Deploy d-433 increased max_model_len to 32768 and gpu_memory_utilization to 0.98, causing CUDA out of memory during engine initialization and keeping vLLM down. | 0.95 | `alert`, `deploy:d-433`, `log:vllm:1`, `log:vllm:2`, `log:vllm:3`, `metric:vllm_up` | vLLM starts up successfully and metric vllm_up returns to 1 after reverting max_model_len and gpu_memory_utilization to previous settings. | vLLM fails to start even with previous configuration settings (max_model_len=4096, gpu_memory_utilization=0.90). |
| 2 | `gpu_held_by_other_process`: An external process held GPU memory preventing vLLM from allocating required memory. | 0.05 | `log:vllm:2`, `metric:gpu_mem_used_gb` | Another process is identified holding GPU memory preventing allocation even with standard configuration settings. | Metric gpu_mem_used_gb dropped to 0.4 GB after vLLM exited, confirming no external process is holding GPU memory. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-433"} — Deploy d-433 changed max_model_len to 32768 and gpu_memory_utilization to 0.98, leading to a CUDA OOM crash on vLLM startup. Rolling back deploy d-433 will restore working configuration values and allow vLLM to start up properly.

**Gate:** proposal `p-ce139f5e` accepted; dry run passed; would run `deploy/rollback.sh d-433`; waiting for human approval (not executed)

**Scored against truth:** true cause `vllm_oom_config`, top-1 ✅, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v1/INC-06.jsonl` · 10 tool calls
