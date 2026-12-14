# INC-07: TrainingJobFailed on train (staging)

> QLoRA smoke run exited 1 within 2 minutes of starting.

**Agent summary:** The QLoRA training job failed because the vllm process remained active on the GPU and held ~19.9GB of GPU memory. A recent code sync deployment (d-W2-sync) deleted serving/.env, causing 'docker compose stop vllm' inside train.sh to crash on missing environment variable GRAFANA_ADMIN_PASSWORD. Stopping vllm manually will release the GPU memory for training.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `gpu_held_by_other_process`: The vllm process was not stopped before training because train.sh failed to execute 'docker compose stop vllm' due to a missing GRAFANA_ADMIN_PASSWORD variable. As a result, vllm remained running and held ~19.9GB of GPU memory, causing the training job to fail with a ValueError when attempting to fit on the GPU. | 0.95 | `alert`, `deploy:d-W2-sync`, `log:host:27`, `log:host:28`, `log:host:29`, `metric:gpu_mem_used_gb`, `metric:vllm_up` | Stopping the vllm service releases GPU memory and allows the training script to load the model on the GPU. | GPU memory is released but training still fails due to CPU/disk offloading. |
| 2 | `bad_deploy_config`: The code-sync deployment (d-W2-sync) removed host-written serving/.env with --delete, missing GRAFANA_ADMIN_PASSWORD required for compose interpolation. | 0.85 | `deploy:d-W2-sync`, `log:host:28` | Re-creating serving/.env with GRAFANA_ADMIN_PASSWORD allows docker compose commands to parse configuration files correctly. | docker compose commands execute successfully without GRAFANA_ADMIN_PASSWORD defined in serving/.env. |

**Suggested runbook:** `stop_service` {"service": "vllm"} — Stopping the vllm container will free the GPU memory it holds (~19.9GB), allowing the QLoRA training job to utilize the GPU.

**Gate:** proposal `p-2d66fafd` accepted; dry run passed; would run `docker stop bos-llm-vllm-1`; waiting for human approval (not executed)

**Scored against truth:** true cause `gpu_held_by_other_process`, top-1 ✅, top-3 ✅, runbook ✅ (expected `stop_service`), evidence grounded ✅

Trace: `results/traces/v2/INC-07.jsonl` · 9 tool calls
