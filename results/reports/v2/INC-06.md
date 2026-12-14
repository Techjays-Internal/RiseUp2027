# INC-06: ModelBackendDown on vllm (staging)

> Gateway reports 100% errors for models base and ft; vLLM health check failing.

**Agent summary:** Deploy d-433 increased vLLM's max_model_len to 32768 and gpu_memory_utilization to 0.98, causing vLLM startup to fail with a CUDA OutOfMemoryError. As a result, vLLM is down and LiteLLM gateway requests for models base and ft are returning errors. Rolling back deploy d-433 will restore the working configuration and bring vLLM back online.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `vllm_oom_config`: Deploy d-433 updated vLLM configuration to max_model_len=32768 and gpu_memory_utilization=0.98, causing vLLM initialization to fail due to a CUDA OutOfMemoryError. | 0.95 | `deploy:d-433`, `log:vllm:1`, `log:vllm:2`, `log:vllm:3`, `metric:vllm_up` | vLLM engine initializes successfully after rolling back deploy d-433 to max_model_len 4096 and gpu_memory_utilization 0.90. | vllm fails to start even with lower max_model_len and gpu_memory_utilization settings. |
| 2 | `gpu_hardware_fault`: Physical GPU or driver fault preventing memory allocation during engine startup. | 0.05 | `log:vllm:2`, `metric:gpu_mem_used_gb` | GPU driver logs (nvidia-smi/dmesg) show hardware Xid errors or lost device events. | GPU is accessible and vLLM starts up correctly under previous memory allocation parameters. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-433"} — Rolling back deploy d-433 will restore vLLM's previous configuration (max_model_len=4096, gpu_memory_utilization=0.90), allowing the model engine to allocate GPU memory cleanly and start up.

**Gate:** proposal `p-1e7f072b` accepted; dry run passed; would run `deploy/rollback.sh d-433`; waiting for human approval (not executed)

**Scored against truth:** true cause `vllm_oom_config`, top-1 ✅, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v2/INC-06.jsonl` · 10 tool calls
