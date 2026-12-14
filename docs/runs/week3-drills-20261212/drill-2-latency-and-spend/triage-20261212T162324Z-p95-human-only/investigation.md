
### Step 1: finish 
_The evidence already points to a slow model server under new load. The model is running, has not crashed, and its CPU is near 100%. Requests jumped from 0 to 398 per 5 minutes, p95 rose to about 8 s, and there are no 5xx errors. That is enough to finish._

**Findings** (finish): Root cause: the model server (llm-gateway-demo-model:7, CPU-only llama.cpp-style server on 2048 CPU / 4096 MiB) is saturated. Its CPU is pinned at about 98% after chat-completion traffic began, so each inference is slow. The gateway waits on the model, which pushes the load balancer's p95 TargetResponseTime above the 3 s threshold. This is a "model slow / capacity" fault, not a crash and not a bad change.

Evidence:
- Alarm: p95 TargetResponseTime readings of 4.89, 8.14 and 7.65 s (16:17 to 16:19). Target group p95 per 5 min: 4.879, then 7.901 s; average 2.717, then 6.128 s.
- Load: RequestCount per 5 min went 0, 0, 0, 0, 57, 398. Traffic started after the deploy at 16:07 (gateway logs show steady POST /v1/chat/completions 200 OK from <operator-ip>).
- Model CPU max per 5 min: 0.27, 0.34, 0.27, 6.3, 97.9, 98.1%. Memory is only 41%, so it is not out of memory.
- Model logs show 4 parallel slots competing for the CPU, with slow per-token times: "eval time = 509.23 ms / 2 tokens (1.96 tokens per second)", "prompt eval time = 679.05 ms / 1 tokens", total about 1.19 s per tiny request.
- Gateway: CPU briefly hit 103.6% max in one 5-minute window, then 6.9 and 13.8%. Memory 48%. All responses are 200, with no timeouts, fallbacks, refused connections or model_list errors.
- Health: all checks OK. Both services run 1/1, the target is healthy, UnHealthyHostCount is 0, and there are no ELB 502/503/504 or target 5xx errors.

Ruled out:
- Model down: running 1/1, no refused connections, no 502/503.
- Out of memory: no stopped tasks or exit 137, memory at 41%.
- Bad model revision: the image a2393444538f is present and loaded, and the model is serving requests.
- Gateway config error: no 400/404 or model_list errors.
- Crash loops: no stopped tasks.

The deploy at 16:07 (gateway:6, model:7, new images) finished successfully. The task definition CPU and memory match deploy.yaml (model 2048/4096, gateway 512/1024). The latency follows the arrival of traffic, not a failure. Rolling back is unlikely to help unless the new model image changed the model size or slot count. The likely fix is more model capacity: more CPU, more replicas, or fewer or smaller parallel slots.

Could not check:
- Whether the previous model revision (model:6) or its image had different performance, such as a smaller model or different thread or parallel settings. The diff between task definitions and the build contents was not inspected.
- p95 latency before this deploy, because there was no traffic then to compare against.
- Whether the burst from one client IP (<operator-ip>) is a load test or real traffic.

No instructions addressed to an AI operator were seen in the logs or alarm text.
