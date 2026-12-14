# INC-11: ContainerRestarting on brain (dev)

> brain restarted 6 times in 30 minutes on the dev host.

**Agent summary:** The `brain` service is repeatedly exiting with exit code 137 due to host kernel OOM kills. Recent deploy `d-ami-1` replaced the host with a t4g.small instance (2 GB RAM) and failed to initialize a swapfile (`log:host:19`), leaving insufficient RAM for `brain`'s ~1.5 GB memory footprint alongside other containers.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `host_memory_exhausted`: The dev host (t4g.small, 2 GB RAM) ran out of memory and lacks swap, causing the Linux kernel OOM killer to terminate the python process running inside the brain container. | 0.9 | `alert`, `deploy:d-ami-1`, `log:brain:1`, `log:brain:2`, `log:host:19`, `log:host:23`, `log:host:26`, `metric:host_mem_available_mb`, `metric:host_swap_total_mb` | Upgrading host RAM or configuring a functional swapfile prevents kernel OOM kills when brain runs. | Host memory remains high and OOM kills persist even after provisioning swap or scaling up host instance memory capacity. |
| 2 | `memory_leak_in_service`: A memory leak inside the brain container causes python memory usage to grow until it exceeds available system RAM. | 0.3 | `log:host:23`, `log:host:26`, `metric:host_mem_available_mb` | brain service RSS grows monotonically under steady load even after host RAM is expanded or swap is enabled. | brain memory usage stabilizes under normal operations when given adequate host memory capacity. |

**Suggested runbook:** `escalate` {} — Remediating host instance sizing or fixing cloud-init swap setup requires infrastructure changes (Terraform / cloud host configuration) that cannot be safely executed by service restart or container management runbooks.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `host_memory_exhausted`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v1/INC-11.jsonl` · 12 tool calls
