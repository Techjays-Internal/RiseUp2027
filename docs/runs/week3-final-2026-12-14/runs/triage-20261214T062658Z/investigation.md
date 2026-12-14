
### Step 1: service_spec (service=model)
_Evidence points strongly to an OOM caused by the 256 MiB container hard limit in task definition :10. Before finishing I'll check that deploy.yaml does not set that limit._

```
service model: runtime serverless-container, port 8080, public false, health path ""
cpu 2048, memory 4096 MiB, replicas 1
built from model (dockerfile "model/Dockerfile", generated false)
env names: (none)
secret env (references, not values): LLAMA_API_KEY <- secret:[REDACTED]
```

### Step 2: finish 
_Enough evidence: revision :10 added a 256 MiB container hard memory limit, deploy.yaml has no such limit, and every :10 task is OOM-killed while loading the model. :8 ran fine. Finishing._

**Findings** (finish): **Root cause:** The model service (llama.cpp server) is out of memory because of a config change made outside infra-pilot. Task definition llm-gateway-demo-model:10 was registered and rolled out at 06:12:29–30Z, 11 minutes before the alarm. It gives the `model` container a hard memory limit of 256 MiB. That is far too small to load /models/model.gguf, so every task is OOM-killed while the model loads, and the service runs 0 of 1 desired tasks.

**Evidence:**
- **Alarm:** llm-gateway-demo-model-running-tasks has been in ALARM since 06:23:56Z (desired minus running = 1). The health check shows model 0/1. The service shows desired 1, running 0, pending 1. The PRIMARY deployment is :10, rollout IN_PROGRESS, 1 failed task. The ACTIVE deployment is :8, 0/0.
- **Task definition :10:** task-level cpu 2048 and memory 4096 MiB, but the `model` container has "hard memory limit 256 MiB, reservation 0 MiB". The image is unchanged: model:176d1619ce80, the same digest as the approved 04:44:55Z deploy. So this is not an image or build change.
- **deploy.yaml (service_spec model):** cpu 2048, memory 4096 MiB, replicas 1, port 8080. There is no 256 MiB container limit, so the running config has drifted from what deploy.yaml intends.
- **Stopped tasks:** four :10 tasks stopped at 11:45:24, 11:47:35, 11:49:45 and 11:51:32 (+05:30). Each one ended with "EssentialContainerExited", container model "exit 137 OutOfMemoryError: container killed due to memory usage". The only :8 task stopped with exit 0, ServiceSchedulerInitiated (replaced by the :10 deployment, not a crash).
- **Service events:** a new task starts about every 1m40s from 11:43:22 to 11:56:13 (+05:30), which is a crash loop. The last steady state was 11:28:06, on :8.
- **Logs:** a startup loop roughly every 100 s (06:18:50, 06:20:34, 06:22:18, 06:23:57, 06:25:34, 06:27:22). Each cycle reaches "load_model: loading model '/models/model.gguf'" and then the next cycle starts. There is no "model loaded" or "listening" line, which fits the container being killed during the load.
- **Metrics:** service MemoryUtilization max is about 31.4% of the 4096 MiB task, and then 1.05% once no task survives. 31.4% is about 1.29 GB, which is roughly what the healthy :8 task used. That is about 5× the 256 MiB limit.
- **Change timeline:** someone (actor <redacted-email>) used the console or CLI, not infra-pilot. They called UpdateService on :8 at 05:09 and 05:25. They registered :9 and deployed it at 05:38. They rolled back to :8 at 05:53, and the :8 deployment completed. Then they registered :10 and deployed it at 06:12. The alarm followed at 06:23:56.

**Ruled out:**
- **Image or pull failure:** same tag and digest as the healthy deploy, and no CannotPullContainerError.
- **Bad model file:** the load starts normally, with no "model file not found" or "failed to load model".
- **Scale to 0:** desired is 1.
- **Health check, port or path:** the model has no health path, and the tasks die with exit 137, not failed health checks.
- **Load or slowness:** the CPU spike to 97% is from the earlier window, while :8 or :9 was running. The current failure is OOM.
- **The "no usable GPU" warnings:** these are informational. The service runs on CPU.
- **Gateway:** its health and route checks pass. Model requests through the gateway will fail while the model has no running task, but I did not look at gateway logs.
- I found no suspicious instructions in logs or alarm text.

**Could not check:**
- The exact container memory settings in :8 and :9. I assume :8 had no 256 MiB limit because it ran steadily, and :9 was rolled back for an unknown reason.
- Who made the out-of-band changes and why (the actor is redacted).
- Gateway logs or 5xx during the outage.

**Fix direction (for the runbook step):** roll the model service back to task definition :8, or redeploy from deploy.yaml. Either way, remove the 256 MiB container hard limit so the container can use the 4096 MiB task memory.
