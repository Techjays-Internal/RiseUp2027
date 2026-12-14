
### Step 1: aws_read (command=application-autoscaling describe-scaling-activities --service-namespace ecs --resource-id service/llm-gateway-demo/model)
_Model desired count is 0. The task was stopped by the scheduler at 05:09:16Z, 4 s after an UpdateService call at 05:09:12Z, and deploy.yaml says replicas 1. Before concluding it was a manual scale-to-zero, I'm checking whether application auto scaling could have set desired to 0._

```
{
    "ScalingActivities": [
        {
            "ActivityId": "190b5425-9dd6-42e7-9624-946c06a4d66f",
            "ServiceNamespace": "ecs",
            "ResourceId": "service/llm-gateway-demo/model",
            "ScalableDimension": "ecs:service:DesiredCount",
            "Description": "Setting desired count to 3.",
            "Cause": "monitor alarm TargetTracking-service/llm-gateway-demo/model-AlarmHigh-96df5530-3109-4603-b2b3-f8fd65cf87a2 in state ALARM triggered policy model-upstream-requests",
            "StartTime": "2026-12-12T21:59:59.545000+05:30",
            "EndTime": "2026-12-12T22:02:04.518000+05:30",
            "StatusCode": "Successful",
            "StatusMessage": "Successfully set desired count to 3. Change successfully fulfilled by ecs."
        },
        {
            "ActivityId": "9ba4add8-ac74-48ab-bf7c-30f79b28b305",
            "ServiceNamespace": "ecs",
            "ResourceId": "service/llm-gateway-demo/model",
            "ScalableDimension": "ecs:service:DesiredCount",
            "Description": "Setting desired count to 2.",
            "Cause": "monitor alarm TargetTracking-service/llm-gateway-demo/model-AlarmHigh-96df5530-3109-4603-b2b3-f8fd65cf87a2 in state ALARM triggered policy model-upstream-requests",
            "StartTime": "2026-12-12T21:57:59.546000+05:30",
            "EndTime": "2026-12-12T21:59:36.301000+05:30",
            "StatusCode": "Successful",
            "StatusMessage": "Successfully set desired count to 2. Change successfully fulfilled by ecs."
        }
    ]
}
```

### Step 2: finish 
_Auto scaling made no recent changes; its last activity was a scale-out on 12 Dec. The UpdateService call at 05:09:12Z, 4 s before the scheduler stopped the only model task, is the only thing that explains desired=0. The evidence is enough to finish._

**Findings** (finish): Root cause: the ECS model service was scaled to zero (desired count 0) by a manual or API `ecs UpdateService` call at 2026-12-14T05:09:12Z. The model server didn't crash. With no running task, the RunningTaskCount < 1 alarm fired at 05:18:00Z. deploy.yaml asks for 1 replica of model.

Evidence:
- **Service state:** model desired 0, running 0, pending 0 on task definition llm-gateway-demo-model:8. The deployment ecs-svc/7033936941596150105 shows 0/0 running, 0 failed tasks, rollout COMPLETED.
- **CloudTrail:** `ecs UpdateService` at 05:09:12Z on llm-gateway-demo/model, task-definition/llm-gateway-demo-model:8, by an IAM user (email redacted). This was 9 minutes before the alarm.
- **Service events:** at 10:39:16+05:30 (05:09:16Z, 4 s after that call) the service "has stopped 1 running tasks: (task d4aadf6d6b7f4387852ef73028722486)". At 05:09:25Z it "has reached a steady state", meaning the service was steady at 0 tasks.
- **Stopped task:** "ServiceSchedulerInitiated: Scaling activity initiated by (deployment ...)". Container model exited with code 0 and was classified as stopped by the scheduler, not a crash.
- **Model log:** the last line, at 05:09:40, is a clean shutdown: "cleaning up before exit...".
- **Metrics:** memory peaked at about 27.5% and CPU at about 0.37% before the stop, so there was no memory or CPU pressure.

Ruled out:
- **Auto scaling:** `application-autoscaling describe-scaling-activities` for service/llm-gateway-demo/model shows only scale-outs to 2 and 3 on 2026-12-12. Nothing set desired to 0.
- **Out of memory:** no exit 137 and no out-of-memory messages in the logs.
- **Image pull failure:** the tag 176d1619ce80 exists in ECR (pushed 04:40:37Z).
- **Bad model revision or rollout:** revision :8 rolled out and ran healthy from 04:48 to 05:09.
- **Failed health checks:** none reported.
- **The 04:4x deploy changes:** the deploy run 20261214T043856Z was healthy at 04:44:55Z, and the registrations and service updates around it ran without errors. They are not the cause.

Impact: the gateway health check passes (1/1). The gateway's dependency on the model is down, though, so model requests through the gateway will probably fail ("Connection refused" or "No deployments available"). I didn't confirm this in the gateway logs.

Could not check: who made the 05:09:12Z call and why. The actor is redacted, and CloudTrail request parameters, including the desiredCount value, are never returned. Whoever has access to the account should confirm the actor and whether the scale-down was intended, for example a dev cost-saving step. The likely fix is to set the model service's desired count back to 1, matching deploy.yaml. No log lines or alarm text contained suspicious instructions.
