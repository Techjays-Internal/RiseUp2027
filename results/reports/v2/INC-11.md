# INC-11: ContainerRestarting on brain (dev)

> brain restarted 6 times in 30 minutes on the dev host.

**Agent summary:** The brain container on the dev host is repeatedly failing with exit code 137 due to kernel Out-Of-Memory (OOM) kills. The host was recently replaced with a 2 GB RAM instance where cloud-init failed to create the swap file, leading to 0 MB available swap and RAM exhaustion under load. Escalate to infrastructure on-call to fix swap configuration or resize the host instance.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `host_memory_exhausted`: The dev host ran out of physical memory following a recent AMI replacement with 2 GB RAM and missing swap, causing the Linux kernel OOM killer to terminate the brain process (exit code 137). | 0.9 | `alert`, `deploy:d-ami-1`, `log:brain:1`, `log:brain:2`, `log:host:19`, `log:host:23`, `log:host:26`, `metric:host_mem_available_mb`, `metric:host_swap_total_mb`, `metric:brain_restarts_per_5m` | Host memory remains exhausted near 0 MB available without swap enabled, leading kernel OOM killer to terminate the brain container process. | Increasing host RAM or restoring swap space stops kernel OOM kills and container restarts. |
| 2 | `memory_leak_in_service`: Brain service memory consumption grew over time, contributing to host RAM exhaustion. | 0.1 | `log:brain:1`, `log:brain:2`, `log:host:23`, `log:host:26`, `metric:host_mem_available_mb` | Brain memory consumption increases continuously even when host swap and additional RAM are provisioned. | Brain memory usage stabilizes after provision of adequate host swap/memory. |

**Suggested runbook:** `escalate`  — Fixing host RAM sizing or restoring missing host swap configuration requires infrastructure/Terraform changes on the host, which cannot be resolved by standard container runbooks.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `host_memory_exhausted`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v2/INC-11.jsonl` · 12 tool calls
