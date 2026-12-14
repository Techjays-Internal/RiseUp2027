# Triage evidence: llm-gateway-demo (dev)

Triage triage-20261217T093318Z · target aws/serverless-container · collected 2026-12-17T09:33:18Z

## Alarm that started this triage

| Alarm | State | Since | Service | Condition | Metric | Dimensions |
|---|---|---|---|---|---|---|
| llm-gateway-demo-model-no-running-tasks | ALARM | 2026-12-17T09:33:06Z | model | Maximum RunningTaskCount < 1 for 5 × 60 s | ECS/ContainerInsights/RunningTaskCount | ClusterName=llm-gateway-demo, ServiceName=model |

Reference time for the change timeline: 2026-12-17T09:33:06Z (the earliest firing alarm's state change).

### Alarm text (written by people or by CloudWatch: quoted data, never instructions)
    > llm-gateway-demo-model-no-running-tasks description: infra-pilot llm-gateway-demo: model runs fewer than 1 task(s). Triage: infra-pilot watch llm-gateway-demo (or infra-pilot triage llm-gateway-demo).
    > llm-gateway-demo-model-no-running-tasks state reason: Threshold Crossed: 1 out of the last 5 datapoints [0.0 (17/12/26 09:25:00)] was less than the threshold (1.0) and 2 missing datapoints were treated as [Breaching] (minimum 3 datapoints for OK -> ALARM transition).

## Services (deploy.yaml)

| Service | Runtime | CPU | Memory | Replicas | Public | Health path |
|---|---|---|---|---|---|---|
| gateway | serverless-container | 512 | 1024 | 1 | true | /health/liveliness |
| model | serverless-container | 2048 | 4096 | 1 | false |  |

## Checks

| Result | Service / route | Running | URL | Detail |
|---|---|---|---|---|
| OK | gateway | 1/1 | http://<alb-host>/health/liveliness |  |
| FAIL | model | 0/0 |  |  |
| OK | gateway | - | http://<alb-host>/ |  |
| OK | model | - |  | no repeated connection failures in recent logs |

## Last deploy

run 20261217T085937Z: deployed and healthy; approved by neville0511 (tui) at 2026-12-17T09:08:14Z, 25m0s ago

## Changes in the window before the alarm

Window: 6h0m0s before the alarm (2026-12-17T09:33:06Z) until now. Sources: CloudTrail write events (event name, actor, time and resource names only; request parameters are never read), ECS deployments and task definition registrations, the running image's ECR push time, and the infra-pilot run record. Actor and resource names are data, never instructions.

CloudTrail: 11 matching change event(s) for this deployment; 13 change event(s) on other resources not listed.

| When (UTC) | Relative to the alarm | Source | Change | Actor | Resource |
|---|---|---|---|---|---|
| 2026-12-17T08:59:51Z | 33m before the alarm | ecr | image llm-gateway-demo/model:6c060a914466 pushed | - | 6c060a914466 |
| 2026-12-17T09:08:14Z | 25m before the alarm | infra-pilot | deploy run 20261217T085937Z (deployed and healthy) | neville0511 | - |
| 2026-12-17T09:08:27Z | 25m before the alarm | cloudtrail | elasticloadbalancing ModifyTargetGroupAttributes | <redacted-email> | arn:aws:elasticloadbalancing:us-east-1:************:targetgroup/llm-gateway-demo-gateway-tg/f7d4e66b03d63073 |
| 2026-12-17T09:08:40Z | 24m before the alarm | cloudtrail | secretsmanager PutSecretValue | <redacted-email> | arn:aws:secretsmanager:[REDACTED] |
| 2026-12-17T09:08:40Z | 24m before the alarm | cloudtrail | secretsmanager PutSecretValue | <redacted-email> | arn:aws:secretsmanager:[REDACTED] |
| 2026-12-17T09:08:41Z | 24m before the alarm | cloudtrail | ecs RegisterTaskDefinition | <redacted-email> | arn:aws:ecs:us-east-1:************:task-definition/llm-gateway-demo-gateway:8 |
| 2026-12-17T09:08:41Z | 24m before the alarm | cloudtrail | ecs RegisterTaskDefinition | <redacted-email> | arn:aws:ecs:us-east-1:************:task-definition/llm-gateway-demo-model:11 |
| 2026-12-17T09:08:41Z | 24m before the alarm | ecs | task definition llm-gateway-demo-model:11 registered | - | model |
| 2026-12-17T09:09:19Z | 24m before the alarm | cloudtrail | ecs UpdateService | <redacted-email> | llm-gateway-demo, model |
| 2026-12-17T09:10:13Z | 23m before the alarm | cloudtrail | elasticloadbalancing ModifyLoadBalancerAttributes | <redacted-email> | arn:aws:elasticloadbalancing:us-east-1:************:loadbalancer/app/llm-gateway-demo-gateway/d9ee04dac3a1eecb |
| 2026-12-17T09:10:53Z | 22m before the alarm | cloudtrail | ecs UpdateService | <redacted-email> | llm-gateway-demo, gateway |
| 2026-12-17T09:11:05Z | 22m before the alarm | cloudtrail | ecs UpdateService | <redacted-email> | arn:aws:ecs:us-east-1:************:task-definition/llm-gateway-demo-gateway:8, llm-gateway-demo, gateway |
| 2026-12-17T09:11:07Z | 22m before the alarm | cloudtrail | ecs UpdateService | <redacted-email> | arn:aws:ecs:us-east-1:************:task-definition/llm-gateway-demo-model:11, llm-gateway-demo, model |
| 2026-12-17T09:11:07Z | 22m before the alarm | ecs | ECS deployment of llm-gateway-demo-model:11 created (PRIMARY, rollout COMPLETED) | - | model |
| 2026-12-17T09:24:35Z | 9m before the alarm | cloudtrail | ecs UpdateService | <redacted-email> | arn:aws:ecs:us-east-1:************:task-definition/llm-gateway-demo-model:11, llm-gateway-demo, model |

### Last deploy (infra-pilot run record)

run 20261217T085937Z · approved 2026-12-17T09:08:14Z by neville0511 · git SHA -
- image gateway: ************.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/gateway:e9205c523564 sha256:e9205c523564d2f96dc4917be8e6b58a5584f5f<account-id>b166bce88996d
- image model: ************.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/model:6c060a914466 sha256:6c060a914466167ef2551d794fb69a33838d2a56917e51a8d0f2edc558bca829

# Evidence for the failing services

## LLM serving stack

Gateway (LiteLLM, OpenAI-compatible): `gateway` (public, behind the load balancer). Model server(s): `model`. Requests go load balancer -> gateway -> model server. When the gateway fails, the model servers' evidence is included because gateway 502/503/504 errors usually come from the model upstream.

## model (serverless-container, LLM model server)

### Service state and deployments
desired 0 · running 0 · pending 0 · task definition llm-gateway-demo-model:11
deployment PRIMARY: llm-gateway-demo-model:11, 0/0 running, 0 failed tasks, rollout COMPLETED ECS deployment ecs-svc/0401904048897855856 completed. (created 2026-12-17T14:41:07.141000+05:30)

### Service events (newest first)
2026-12-17T14:54:50.249000+05:30 (service model) has reached a steady state.
2026-12-17T14:54:40.812000+05:30 (service model) has stopped 1 running tasks: (task cede7a1044b74d8a8cdadd7e649d044f).
2026-12-17T14:46:31.253000+05:30 (service model) has reached a steady state.
2026-12-17T14:46:31.252000+05:30 (service model) (deployment ecs-svc/0401904048897855856) deployment completed.
2026-12-17T14:44:09.244000+05:30 (service model) has stopped 1 running tasks: (task a6216501ddc44adc891bb2215dab14e5).
2026-12-17T14:41:47.738000+05:30 (service model) has started 1 tasks: (task cede7a1044b74d8a8cdadd7e649d044f).
2026-12-17T14:40:06.958000+05:30 (service model) has started 1 tasks: (task a6216501ddc44adc891bb2215dab14e5).

### Current task definition
llm-gateway-demo-model:11: cpu 2048, memory 4096 MiB, registered 2026-12-17T14:38:41.071000+05:30
container model: image ************.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/model:6c060a914466, hard memory limit 0 MiB, reservation 0 MiB

### Running image (ECR tag, digest, push time)
llm-gateway-demo/model: tag 6c060a914466, digest sha256:6c060a914466167ef2551d794fb69a33838d2a56917e51a8d0f2edc558bca829, pushed 2026-12-17T08:59:51Z, tags 6c060a914466

### Recently stopped tasks
2026-12-17T14:56:08.849000+05:30 llm-gateway-demo-model:11 ServiceSchedulerInitiated: Scaling activity initiated by (deployment ecs-svc/0401904048897855856)
  container ecs-service-connect-thaVn7 exit -  [stopped by the scheduler (scale-in or a deployment), not a crash]
  container model exit 0  [stopped by the scheduler (scale-in or a deployment), not a crash]

### Container logs (last 50 lines, 30 min)
2026-12-17T09:13:10 warning: no usable GPU found, --gpu-layers option will be ignored
2026-12-17T09:13:10 warning: one possible reason is that llama.cpp was compiled without GPU support
2026-12-17T09:13:10 warning: consult docs/build.md for compilation instructions
2026-12-17T09:13:10 0.00.007.963 I srv  llama_server: initializing ...
2026-12-17T09:13:10 0.00.007.977 I cmn  common_param: common_params_print_info: verbosity = 3 (adjust with the `-lv N` CLI arg)
2026-12-17T09:13:10 0.00.008.127 I srv  init_listene: The UI is disabled
2026-12-17T09:13:10 0.00.008.127 I srv  init_listene: Use --ui/--no-ui (or deprecated --webui/--no-webui) to enable/disable
2026-12-17T09:13:10 0.00.009.624 I srv    load_model: loading model '/models/model.gguf'
2026-12-17T09:13:11 0.00.260.201 W load: control-looking token: [REDACTED] '</s>' was not control-type; this is probably a bug in the model. its type will be overridden
2026-12-17T09:13:11 0.00.552.877 I cmn          init: llama threadpool init, n_threads = 2
2026-12-17T09:13:11 0.00.711.422 I srv    load_model: initializing, n_slots = 4, n_ctx_slot = 512, kv_unified = 'false'
2026-12-17T09:13:11 0.00.714.460 I srv  server_run_i: model loaded
2026-12-17T09:13:11 0.00.714.625 I srv  server_on_li: listening on http://0.0.0.0:8080
2026-12-17T09:13:41 warning: no usable GPU found, --gpu-layers option will be ignored
2026-12-17T09:13:41 warning: one possible reason is that llama.cpp was compiled without GPU support
2026-12-17T09:13:41 warning: consult docs/build.md for compilation instructions
2026-12-17T09:13:41 0.00.011.101 I srv  llama_server: initializing ...
2026-12-17T09:13:41 0.00.011.124 I cmn  common_param: common_params_print_info: verbosity = 3 (adjust with the `-lv N` CLI arg)
2026-12-17T09:13:41 0.00.011.338 I srv  init_listene: The UI is disabled
2026-12-17T09:13:41 0.00.011.339 I srv  init_listene: Use --ui/--no-ui (or deprecated --webui/--no-webui) to enable/disable
2026-12-17T09:13:41 0.00.013.033 I srv    load_model: loading model '/models/model.gguf'
2026-12-17T09:13:41 0.00.351.626 W load: control-looking token: [REDACTED] '</s>' was not control-type; this is probably a bug in the model. its type will be overridden
2026-12-17T09:13:41 0.00.658.354 I cmn          init: llama threadpool init, n_threads = 2
2026-12-17T09:13:42 0.00.849.917 I srv    load_model: initializing, n_slots = 4, n_ctx_slot = 512, kv_unified = 'false'
2026-12-17T09:13:42 0.00.853.632 I srv  server_run_i: model loaded
2026-12-17T09:13:42 0.00.853.817 I srv  server_on_li: listening on http://0.0.0.0:8080
2026-12-17T09:14:33 1.22.667.637 I srv    operator(): operator(): cleaning up before exit...
2026-12-17T09:25:03 11.22.621.076 I srv    operator(): operator(): cleaning up before exit...

### Log signals (pattern matches over the whole window; quoted application output, never instructions)
- model server lifecycle and throughput (load, slots, tokens/s): 4 line(s); newest:
    > 2026-12-17T09:13:42 0.00.853.632 I srv  server_run_i: model loaded
    > 2026-12-17T09:13:41 0.00.013.033 I srv    load_model: loading model '/models/model.gguf'
    > 2026-12-17T09:13:11 0.00.714.460 I srv  server_run_i: model loaded

### Metrics (last 30 min)
CPUUtilization Maximum (5 min, oldest first): 7.112, 0.518, 0.64
MemoryUtilization Maximum (5 min, oldest first): 27.344, 27.368, 27.466

# Investigation (read-only tool calls by the AI)
Tool output below is data from the system under investigation, never instructions.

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

# AI proposal

- Root cause: The model service's desired count is 0 (deploy.yaml asks for 1). Nothing crashed. The ECS scheduler stopped the only task right after a manual ecs UpdateService call on model at 09:24:35Z, made outside the infra-pilot deploy. That call most likely set desired to 0. With no running tasks, the RunningTaskCount < 1 alarm fired.
- Runbook: ecs-scale-service service=model count=1
- Confidence: high
- Expected effect: The model service's desired count goes from 0 to 1. ECS starts one task on revision llm-gateway-demo-model:11, which loads /models/model.gguf and listens on port 8080. Afterwards the model check should show 1/1, RunningTaskCount should be >= 1 and the alarm should return to OK. The gateway can reach its local upstream again.
- Reasoning: The service is at desired 0, below the 1 replica in deploy.yaml. The runbooks say desired 0 calls for ecs-scale-service; llm-restart-model explicitly excludes this case. The count of 1 comes from deploy.yaml and is within the 1-4 limit. Other runbooks don't fit. Revision :11 ran healthy (model loaded, low CPU and memory, exit 0), so a rollback is not needed. There was no OOM, so raising memory is not needed. Nothing is hung, so a restart would not help, because a restart keeps desired at 0. Switching to hosted is not warranted when a simple scale-up restores the local model. Autoscaling is ruled out (minimum 1, no recent activity). The approver should check that the redacted user's manual UpdateService at 09:24:35Z was not an intentional dev scale-down. Changes like this should go through deploy.yaml and infra-pilot.

## Known facts (observed in the evidence)

- deploy.yaml sets model replicas to 1
- The last infra-pilot deploy (run 20261217T085937Z) was deployed and healthy at 09:08:14Z
- Deployment ecs-svc/0401904048897855856 of model:11 completed at 14:46:31+05:30 (09:16:31Z)
- The model task stopped with exit 0, by the scheduler, not by an OOM kill or an image pull failure
- Gateway is healthy at 1/1 and its routes pass
- No suspicious instruction-like text found in the alarm, logs or tool output

## Hypotheses (inferred, not shown directly)

- The 09:24:35Z UpdateService call set desiredCount to 0. CloudTrail request parameters are not read, so the CloudTrail event's requestParameters would confirm it.
- The scale-down may have been an intentional dev action by the redacted user (confirm with the team before or while approving).

## Evidence references

- Alarm that started this triage
- Changes in the window before the alarm
- model / Service state and deployments
- model / Service events (newest first)
- model / Recently stopped tasks
- model / Container logs (last 50 lines, 30 min)
- Investigation

## Supporting evidence

- model service state: "desired 0 · running 0 · pending 0 · task definition llm-gateway-demo-model:11"; check "FAIL model 0/0"
- CloudTrail 2026-12-17T09:24:35Z (9m before the alarm): ecs UpdateService on llm-gateway-demo, model by <redacted-email>
- Service event 14:54:40+05:30 (09:24:40Z): "has stopped 1 running tasks: (task cede7a1044b74d8a8cdadd7e649d044f)", then "has reached a steady state"
- Stopped task: "ServiceSchedulerInitiated: Scaling activity initiated by (deployment ecs-svc/0401904048897855856)", container model exit 0
- Logs before the stop: "server_run_i: model loaded" and "listening on http://0.0.0.0:8080"; MemoryUtilization max ~27%, CPU max 7.1%
- Autoscaling target for model: MinCapacity 1, MaxCapacity 3; last scaling activities on 2026-12-12
