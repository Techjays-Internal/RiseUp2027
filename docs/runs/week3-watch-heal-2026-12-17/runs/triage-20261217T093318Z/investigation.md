
### Step 1: aws_read (command=application-autoscaling describe-scalable-targets --service-namespace ecs)
_Desired count is 0 and an UpdateService on model happened at 09:24:35Z, just before the task stop at 09:24:40Z. I'll check whether autoscaling could have set desired to 0, to rule it out._

```
{
    "ScalableTargets": [
        {
            "ServiceNamespace": "ecs",
            "ResourceId": "service/llm-gateway-demo/model",
            "ScalableDimension": "ecs:service:DesiredCount",
            "MinCapacity": 1,
            "MaxCapacity": 3,
            "RoleARN": "arn:aws:iam::************:role/aws-service-role/ecs.application-autoscaling.amazonaws.com/AWSServiceRoleForApplicationAutoScaling_ECSService",
            "CreationTime": "2026-12-17T14:39:20.021000+05:30",
            "SuspendedState": {
                "DynamicScalingInSuspended": false,
                "DynamicScalingOutSuspended": false,
                "ScheduledScalingSuspended": false
            },
            "ScalableTargetARN": "arn:aws:application-autoscaling:us-east-1:************:scalable-target/0ec5bc72d46fa9e94bffa0f14e7fee32f7c3"
        },
        {
            "ServiceNamespace": "ecs",
            "ResourceId": "service/llm-gateway-demo/gateway",
            "ScalableDimension": "ecs:service:DesiredCount",
            "MinCapacity": 1,
            "MaxCapacity": 2,
            "RoleARN": "arn:aws:iam::************:role/aws-service-role/ecs.application-autoscaling.amazonaws.com/AWSServiceRoleForApplicationAutoScaling_ECSService",
            "CreationTime": "2026-12-17T14:40:53.726000+05:30",
            "SuspendedState": {
                "DynamicScalingInSuspended": false,
                "DynamicScalingOutSuspended": false,
                "ScheduledScalingSuspended": false
            },
            "ScalableTargetARN": "arn:aws:application-autoscaling:us-east-1:************:scalable-target/0ec5a26fda922d5a40a09aed75b6fa72450a"
        }
    ]
}
```

### Step 2: aws_read (command=application-autoscaling describe-scaling-activities --service-namespace ecs --resource-id service/llm-gateway-demo/model)
_The autoscaling minimum for model is 1, so a policy should not set desired to 0. To rule autoscaling out completely, I'll check its scaling activities for the model service._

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

### Step 3: finish 
_Autoscaling has had no recent activity and its minimum is 1. The task stopped cleanly (exit 0) and was ServiceSchedulerInitiated. Five seconds earlier, at 09:24:35Z, a user made a manual UpdateService call on model, and desired is now 0. That explains the alarm, so I'm finishing._

**Findings** (finish): **Root cause:** Someone changed the ECS desired count for the `model` service from 1 (the value in deploy.yaml) to 0, outside infra-pilot. CloudTrail shows a manual `ecs UpdateService` call on `llm-gateway-demo/model` at 2026-12-17T09:24:35Z. The actor is a user whose email address is redacted. Five seconds later ECS stopped the only running task. Nothing crashed. The alarm `llm-gateway-demo-model-no-running-tasks` (RunningTaskCount < 1) fired at 09:33:06Z as a direct result of the scale-to-zero.

**Evidence:**
- **Service state now:** desired 0, running 0, pending 0, on task definition `llm-gateway-demo-model:11`. deploy.yaml says replicas 1, and the check shows "FAIL model 0/0".
- **Timeline:**
  - The infra-pilot deploy (run 20261217T085937Z) finished healthy at 09:08:14Z. Deployment `ecs-svc/0401904048897855856` completed at 09:16:31Z (14:46:31 +05:30) with task `cede7a1044b74d8a8cdadd7e649d044f` running.
  - 09:24:35Z: a manual `UpdateService` call on model, carrying the task-definition ARN `:11`.
  - 09:24:40Z (14:54:40 +05:30): "has stopped 1 running tasks: (task cede7a1044b74d8a8cdadd7e649d044f)".
  - 09:24:50Z: "has reached a steady state" at 0 tasks.
- **How the task stopped:** "ServiceSchedulerInitiated: Scaling activity initiated by (deployment ...)". The model container exited with code 0, meaning the scheduler stopped it on purpose. It was not an OOM kill and not an image pull failure.
- **Logs before the stop were healthy:** "model loaded" and "listening on http://0.0.0.0:8080", then "cleaning up before exit..." at 09:25:03.
- **Metrics before the stop were low:** memory peaked at about 27% and CPU at 0.5–7%.

**Ruled out:**
- **Application Auto Scaling:** the model's scalable target has MinCapacity 1 and MaxCapacity 3, with nothing suspended. Its only scaling activities are from 2026-12-12 (scaling out to 2 and then 3). Nothing has set desired to 0.
- **The new revision and image (`model:11`, image `6c060a914466`):** the task started, loaded the model and served without errors. The deploy rollout completed and was healthy.
- **Gateway:** it is healthy at 1/1.

**Not checked:**
- CloudTrail doesn't return request parameters, so I can't see the desired-count value in the 09:24:35Z call directly. The timing and the current desired count of 0 strongly suggest it was set to 0.
- The actor's identity is redacted, so I can't say who made the change or why. The team should confirm it wasn't an intentional dev scale-down before restoring desired to 1.
- Restoring desired to 1 would also bring the service back in line with deploy.yaml.

Nothing suspicious turned up in the alarm text or the logs.
