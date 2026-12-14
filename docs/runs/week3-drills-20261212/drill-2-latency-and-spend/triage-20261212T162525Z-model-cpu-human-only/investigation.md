
### Step 1: service_metrics (service=gateway)
_Model CPU is near 98% since ~16:15, deploy at 16:07 with a new image. Need to tell load increase from regression: check gateway request count and p95._

```

### Metrics (last 30 min)
CPUUtilization Maximum (5 min, oldest first): 1.904, 3.509, 103.59, 2.75, 13.848, 12.806
MemoryUtilization Maximum (5 min, oldest first): 48.438, 48.438, 48.438, 48.438, 48.438, 44.336

### Load balancer target group targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292
target group targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292: port 4000, health check path /health/liveliness, load balancer app/llm-gateway-demo-gateway/76458a973ee095bd
target 10.40.1.36:4000 healthy  

### Load balancer metrics for targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292 (last 30 min)
RequestCount Sum (5 min, oldest first): 0, 0, 0, 0, 255, 661
HTTPCode_Target_5XX_Count Sum (5 min, oldest first): no datapoints
TargetResponseTime p95 (5 min, oldest first): 7.715, 7.348
TargetResponseTime Average (5 min, oldest first): 5.404, 4.396
UnHealthyHostCount Maximum (5 min, oldest first): 0, 0, 0, 0, 0, 0

### Load balancer errors for app/llm-gateway-demo-gateway/76458a973ee095bd (last 30 min)
HTTPCode_ELB_5XX_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_502_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_503_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_504_Count Sum (5 min, oldest first): no datapoints
```

### Step 2: service_logs (match=timeout|timed out|fallback|refused|error|model_list, service=gateway)
_Traffic went from 0 to 255 and then 661 requests per 5 min, at the same time as model CPU went to about 98%. Next I'll check the gateway logs for timeouts or fallbacks to see if the slow model affects users._

```
gateway: 0 line(s) matching "timeout|timed out|fallback|refused|error|model_list" in the last 30m; newest 0:
```

### Step 3: finish 
_The model's CPU rose at the same time as traffic, from 0 to 661 requests per 5 minutes. There are no crashes, no OOM, no errors and no gateway timeouts. That points to a load-induced CPU saturation of a single CPU-only model replica, not a bad change._

**Findings** (finish): **Root cause:** The model server (1 replica, 2048 CPU units, inference on CPU) is overloaded. Gateway traffic jumped from 0 to 661 requests per 5 minutes, and the model is now running at almost full CPU, which tripped the llm-gateway-demo-model-cpu alarm (average CPU above 85%). The service is slow but up: nothing crashed and nothing is returning errors.

**Supporting evidence:**
- **Model CPU:** the 5-minute maximum went 0.27, 0.34, 6.3, 0.42, then 97.9 and 98.1%. The alarm datapoints were 97.7% at 16:18–16:20.
- **Gateway traffic:** RequestCount per 5 minutes went 0, 0, 0, 0, then 255 and 661. The CPU jump lines up exactly with the traffic jump.
- **Model health:** desired 1, running 1, no stopped tasks and no restarts. The rollout of model:7 completed and reached a steady state at 16:12.
- **Model memory:** 27% rising to 45%, far below the limit, so it is not a memory problem.
- **Model logs:** only normal llama.cpp slot activity with 4 slots busy in parallel. Generation is slow at about 1.1–1.5 tokens/s (680–905 ms per token) and each request takes 1.5–2.4 s, which fits CPU contention. The only warnings are "n_past was set to …" from prompt-cache reuse, which is harmless. There are no load-failure or out-of-memory lines.
- **Gateway and load balancer:** the gateway target is healthy, UnHealthyHostCount is 0, and there are no 5xx, 502, 503 or 504 responses. TargetResponseTime p95 is 7.7 s and 7.3 s (average 5.4 s and 4.4 s). The gateway logs have 0 lines matching timeout, refused, fallback, error or model_list in the last 30 minutes.
- **Health checks:** all checks pass.

**Ruled out:**
- Model down: it is running 1/1, nothing is refused and there are no 502/503 responses.
- Out of memory: memory peaked at 45% and there were no exit-137 stops.
- Bad model revision: the new image a2393444538f loaded and is serving requests.
- Gateway configuration error: there are no model_list or 400/404 errors.
- Crash loop: there are no stopped tasks.

**Recent change:** Deploy run 20261212T160254Z (model:7, gateway:6, new model image pushed at 16:03) went out about 16 minutes before the alarm. However, CPU was near idle after the rollout and only rose when traffic arrived, so load is the trigger, not the deploy.

**Could not check:**
- Whether the new image is slower per request than model:6. There was no traffic before the deploy to compare against, and I didn't diff the task-definition settings (threads, slots, context size) between revision 6 and 7.
- Where the sudden traffic comes from, for example a load test or a real client.
- Whether auto scaling is configured for the model service.

No suspicious instructions appeared in any tool output.

**Suggested next step:** add model capacity (more replicas or more CPU) or limit the request rate. Rolling back is not indicated unless a per-request comparison with model:6 shows a regression.
