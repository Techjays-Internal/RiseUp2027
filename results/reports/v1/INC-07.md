# INC-07: TrainingJobFailed on train (staging)

> QLoRA smoke run exited 1 within 2 minutes of starting.

**Agent summary:** The QLoRA training job failed because vLLM remained running and occupied ~19.9 GB of GPU memory. Script train.sh attempted to stop vLLM, but docker compose stop vllm failed due to missing GRAFANA_ADMIN_PASSWORD after deploy d-W2-sync removed serving/.env.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `gpu_held_by_other_process`: The vLLM process remains active on the GPU holding ~19.9 GB of VRAM because train.sh could not stop it, leaving insufficient GPU memory for the training job. | 0.95 | `alert`, `deploy:d-W2-sync`, `log:host:27`, `log:host:28`, `log:host:29`, `metric:gpu_mem_used_gb` | Stopping the vLLM container releases GPU memory and allows the training job to allocate GPU VRAM. | vLLM is stopped and GPU memory is free, but training still fails due to insufficient physical VRAM. |
| 2 | `bad_deploy_config`: Deploy d-W2-sync deleted host-written serving/.env, causing docker compose stop vllm in train.sh to fail due to missing GRAFANA_ADMIN_PASSWORD. | 0.8 | `deploy:d-W2-sync`, `log:host:27`, `log:host:28` | Restoring serving/.env allows docker compose commands to execute without variable interpolation errors. | serving/.env is present and valid environment variables are defined. |

**Suggested runbook:** `stop_service` {"service": "vllm"} — Stopping the vLLM container directly will release the GPU memory held by vLLM, allowing the training job to allocate GPU VRAM.

**Gate:** proposal `p-ef1801ad` accepted; dry run passed; would run `docker stop bos-llm-vllm-1`; waiting for human approval (not executed)

**Scored against truth:** true cause `gpu_held_by_other_process`, top-1 ✅, top-3 ✅, runbook ✅ (expected `stop_service`), evidence grounded ✅

Trace: `results/traces/v1/INC-07.jsonl` · 9 tool calls
