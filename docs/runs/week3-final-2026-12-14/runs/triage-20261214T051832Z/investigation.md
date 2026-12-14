
### Step 1: finish 
_The model service has desired 0 and running 0. Its only task was stopped by the scheduler with exit 0, 4 s after an UpdateService call on model at 05:09:12Z. That call kept the same task definition (:8), so it was a manual scale-to-zero, not a crash or a bad revision. The evidence is conclusive, so I'm finishing._

**Findings** (finish): Root cause: someone set the ECS service `model` to desired count 0 with an UpdateService call at 2026-12-14T05:09:12Z, 9 minutes before the alarm. The scheduler then stopped the only task. The model did not crash, run out of memory or fail to load. deploy.yaml wants 1 replica, so the live service no longer matches the spec.

Evidence:
- Service state: desired 0, running 0, pending 0. The PRIMARY deployment llm-gateway-demo-model:8 shows "0/0 running, 0 failed tasks, rollout COMPLETED".
- CloudTrail: "ecs UpdateService … task-definition/llm-gateway-demo-model:8, llm-gateway-demo, model" at 05:09:12Z (actor redacted). The task definition did not change (:8 before and after), so the call only changed the scaling settings. No application auto scaling events appear in the window.
- Service event at 10:39:16+05:30 (= 05:09:16Z): "has stopped 1 running tasks: (task d4aadf6d6b7f4387852ef73028722486)". Steady state followed at 05:09:25Z and no replacement task was started.
- The stopped task's reason was "ServiceSchedulerInitiated: Scaling activity initiated by (deployment …)". Container model exited with code 0, classified as stopped by the scheduler (scale-in), not a crash.
- Model logs: the last line is "05:09:40 … cleaning up before exit...", a clean shutdown. Before that the model logged "model loaded" and "listening on http://0.0.0.0:8080", with no out-of-memory or load errors.
- Metrics before the stop were normal: memory peaked at about 27.5%, CPU at about 0.35–7%.
- The alarm matches this: RunningTaskCount was 0.0 at 05:10, and the missing datapoints after it were treated as breaching.

Ruled out:
- Out of memory: exit code 0 and memory around 27%.
- Image or model-file problems: the 176d1619ce80 image was pulled, the model loaded, and the server was healthy from 04:50 to 05:09.
- The 04:45–04:48 deploy: it was reported healthy, and the task it started (d4aadf6d…) ran for about 20 minutes. The earlier task stop at 04:50:50Z (task 3b27cf2b…) was the normal rollout replacing a task.
- Health check failures: the model has no health path and the stop was a scheduler action.
- Gateway: its checks pass (1/1). Requests sent to the model will fail while the model is at 0 tasks.

Could not check:
- Who made the 05:09:12Z UpdateService call, or why. The actor is redacted and request parameters are not returned. It could be a deliberate cost-saving scale-down in dev, so confirm with the team before restoring desired count 1 (the deploy.yaml value).
- Gateway logs for errors since 05:09 (likely "Connection refused" or "No deployments available").

No suspicious instructions were found in any log line or alarm text.
