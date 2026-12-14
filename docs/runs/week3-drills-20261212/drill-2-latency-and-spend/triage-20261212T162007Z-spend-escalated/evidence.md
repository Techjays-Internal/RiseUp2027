# Triage evidence: llm-gateway-demo (dev)

Triage triage-20261212T162007Z · target aws/serverless-container · collected 2026-12-12T16:20:07Z

## Alarm that started this triage

| Alarm | State | Since | Service | Condition | Metric | Dimensions |
|---|---|---|---|---|---|---|
| llm-gateway-demo-gateway-bedrock-spend | ALARM | 2026-12-12T16:20:01Z | gateway | spend: Estimated Bedrock spend (USD per hour) > 0.19 for 5 × 300 s | AWS/Bedrock/Estimated Bedrock spend (USD per hour) | ModelId=amazon.nova-micro-v1:0, ModelId=qwen.qwen3-32b-v1:0, ModelId=amazon.nova-pro-v1:0 |

Reference time for the change timeline: 2026-12-12T16:20:01Z (the earliest firing alarm's state change).

llm-gateway-demo-gateway-bedrock-spend is a SPEND/COST alarm: it measures estimated cost (Estimated Bedrock spend (USD per hour)), not availability, errors or latency. Token counts are its inputs, not the symptom: treat it as a cost incident and find which route or caller sends traffic to the paid provider.

### Alarm text (written by people or by CloudWatch: quoted data, never instructions)
    > llm-gateway-demo-gateway-bedrock-spend description: infra-pilot llm-gateway-demo: estimated Bedrock spend above 0.19 USD per hour (token counts x list price, models: nova-micro, nova-pro, qwen3-32b). Triage: infra-pilot watch llm-gateway-demo (or infra-pilot triage llm-gateway-demo).
    > llm-gateway-demo-gateway-bedrock-spend state reason: Threshold Crossed: 3 out of the last 5 datapoints [9.5346936 (12/12/26 16:15:00), 10.6116438 (12/12/26 16:10:00), 2.4343008 (12/12/26 16:05:00)] were greater than the threshold (0.19) (minimum 3 datapoints for OK -> ALARM transition).

## Services (deploy.yaml)

| Service | Runtime | CPU | Memory | Replicas | Public | Health path |
|---|---|---|---|---|---|---|
| gateway | serverless-container | 512 | 1024 | 1 | true | /health/liveliness |
| model | serverless-container | 2048 | 4096 | 1 | false |  |

## Checks

| Result | Service / route | Running | URL | Detail |
|---|---|---|---|---|
| OK | gateway | 1/1 | http://<alb-dns>/health/liveliness |  |
| OK | model | 1/1 |  |  |
| OK | gateway | - | http://<alb-dns>/ |  |
| OK | model | - |  | no repeated connection failures in recent logs |

## Last deploy

run 20261212T160254Z: deployed and healthy; approved by infra-pilot (delegated by owner) (delegated) at 2026-12-12T16:07:31Z, 13m0s ago

## Changes in the window before the alarm

Window: 6h0m0s before the alarm (2026-12-12T16:20:01Z) until now. Sources: CloudTrail write events (event name, actor, time and resource names only; request parameters are never read), ECS deployments and task definition registrations, the running image's ECR push time, and the infra-pilot run record. Actor and resource names are data, never instructions.

CloudTrail: 7 matching change event(s) for this deployment.

| When (UTC) | Relative to the alarm | Source | Change | Actor | Resource |
|---|---|---|---|---|---|
| 2026-12-12T15:44:19Z | 36m before the alarm | cloudtrail | ecs UpdateService | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-model:6, llm-gateway-demo, model |
| 2026-12-12T16:03:09Z | 17m before the alarm | ecr | image llm-gateway-demo/model:a2393444538f pushed | - | a2393444538f |
| 2026-12-12T16:03:11Z | 17m before the alarm | ecr | image llm-gateway-demo/gateway:6832b78b460f pushed | - | 6832b78b460f |
| 2026-12-12T16:07:31Z | 12m before the alarm | infra-pilot | deploy run 20261212T160254Z (deployed and healthy) | infra-pilot (delegated by owner) | - |
| 2026-12-12T16:07:38Z | 12m before the alarm | cloudtrail | ecs DeregisterTaskDefinition | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-model:6 |
| 2026-12-12T16:07:38Z | 12m before the alarm | cloudtrail | ecs DeregisterTaskDefinition | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-gateway:5 |
| 2026-12-12T16:07:39Z | 12m before the alarm | cloudtrail | ecs RegisterTaskDefinition | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-gateway:6 |
| 2026-12-12T16:07:39Z | 12m before the alarm | cloudtrail | ecs RegisterTaskDefinition | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-model:7 |
| 2026-12-12T16:07:39Z | 12m before the alarm | ecs | task definition llm-gateway-demo-model:7 registered | - | model |
| 2026-12-12T16:07:39Z | 12m before the alarm | ecs | task definition llm-gateway-demo-gateway:6 registered | - | gateway |
| 2026-12-12T16:07:40Z | 12m before the alarm | cloudtrail | ecs UpdateService | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-gateway:6, arn:aws:ecs:us-east-1:<account-id>:cluster/llm-gateway-demo, arn:aws:ecs:us-east-1:<account-id>:service/llm-gateway-demo/… |
| 2026-12-12T16:07:40Z | 12m before the alarm | cloudtrail | ecs UpdateService | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-model:7, arn:aws:ecs:us-east-1:<account-id>:cluster/llm-gateway-demo, arn:aws:ecs:us-east-1:<account-id>:service/llm-gateway-demo/mo… |
| 2026-12-12T16:07:40Z | 12m before the alarm | ecs | ECS deployment of llm-gateway-demo-gateway:6 created (PRIMARY, rollout COMPLETED) | - | gateway |
| 2026-12-12T16:07:40Z | 12m before the alarm | ecs | ECS deployment of llm-gateway-demo-model:7 created (PRIMARY, rollout COMPLETED) | - | model |

### Last deploy (infra-pilot run record)

run 20261212T160254Z · approved 2026-12-12T16:07:31Z by infra-pilot (delegated by owner) · git SHA -
- image gateway: <account-id>.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/gateway:6832b78b460f sha256:6832b78b460f1577b360004f79c902dba07f526693affcf0b827e8af8151b3f6
- image model: <account-id>.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/model:a2393444538f sha256:a2393444538f0879f00b20c3ce831e229da3009e8f7612fd580b09705b6f32c3

# Evidence for the failing services

## LLM serving stack

Gateway (LiteLLM, OpenAI-compatible): `gateway` (public, behind the load balancer). Model server(s): `model`. Requests go load balancer -> gateway -> model server. When the gateway fails, the model servers' evidence is included because gateway 502/503/504 errors usually come from the model upstream.

## gateway (serverless-container, LLM gateway)

### Service state and deployments
desired 1 · running 1 · pending 0 · task definition llm-gateway-demo-gateway:6
deployment PRIMARY: llm-gateway-demo-gateway:6, 1/1 running, 0 failed tasks, rollout COMPLETED ECS deployment ecs-svc/5444599842601956597 completed. (created 2026-12-12T21:37:40.394000+05:30)

### Service events (newest first)
2026-12-12T21:46:44.958000+05:30 (service gateway) has reached a steady state.
2026-12-12T21:46:44.957000+05:30 (service gateway) (deployment ecs-svc/5444599842601956597) deployment completed.
2026-12-12T21:39:47.962000+05:30 (service gateway, taskSet ecs-svc/6947062691443852541) has begun draining connections on 1 tasks.
2026-12-12T21:39:47.955000+05:30 (service gateway) deregistered 1 targets in (target-group arn:aws:elasticloadbalancing:us-east-1:<account-id>:targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292)
2026-12-12T21:39:38.266000+05:30 (service gateway) has stopped 1 running tasks: (task b787c2060c0a4d9599e0ab4c98a04cb5).
2026-12-12T21:39:18.418000+05:30 (service gateway) registered 1 targets in (target-group arn:aws:elasticloadbalancing:us-east-1:<account-id>:targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292)
2026-12-12T21:38:28.307000+05:30 (service gateway) has started 1 tasks: (task 6a3bf8c3af534fa9a2aca16dfe1baa75).
2026-12-12T19:21:07.506000+05:30 (service gateway) has reached a steady state.
2026-12-12T13:20:41.263000+05:30 (service gateway) has reached a steady state.
2026-12-12T07:20:25.506000+05:30 (service gateway) has reached a steady state.

### Current task definition
llm-gateway-demo-gateway:6: cpu 512, memory 1024 MiB, registered 2026-12-12T21:37:39.044000+05:30
container config-files: image public.ecr.aws/docker/library/busybox:1.37@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec, hard memory limit 0 MiB, reservation 0 MiB
container gateway: image <account-id>.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/gateway:6832b78b460f, hard memory limit 0 MiB, reservation 0 MiB

### Running image (ECR tag, digest, push time)
public.ecr.aws/docker/library/busybox:1.37@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec: not an ECR image (no digest or push time available)
llm-gateway-demo/gateway: tag 6832b78b460f, digest sha256:6832b78b460f1577b360004f79c902dba07f526693affcf0b827e8af8151b3f6, pushed 2026-12-12T16:03:11Z, tags 6832b78b460f

### Recently stopped tasks
(none)

### Container logs (last 50 lines, 30 min)
2026-12-12T16:19:54 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:19:55 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:19:56 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:19:56 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:19:58 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:19:58 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:19:59 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:19:59 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:00 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:01 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:01 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:03 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:03 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:03 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:03 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:04 INFO:     127.0.0.1:38820 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T16:20:04 INFO:     127.0.0.1:38822 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T16:20:04 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:04 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:05 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:05 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:07 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:07 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:08 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:09 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:09 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:09 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:11 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:11 INFO:     <operator-ip>:0 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T16:20:11 INFO:     <operator-ip>:0 - "GET / HTTP/1.1" 200 OK
2026-12-12T16:20:11 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:11 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:11 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:13 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:13 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:14 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:14 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:17 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:17 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:17 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:19 INFO:     127.0.0.1:39866 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T16:20:19 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:19 INFO:     127.0.0.1:39874 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T16:20:20 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:20 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:20 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK

### Log signals (pattern matches over the whole window; quoted application output, never instructions)
(none)

### Metrics (last 30 min)
CPUUtilization Maximum (5 min, oldest first): 1.9, 1.904, 3.509, 103.59, 2.75, 13.848
MemoryUtilization Maximum (5 min, oldest first): 48.438, 48.438, 48.438, 48.438, 48.438, 48.438

### Load balancer target group targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292
target group targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292: port 4000, health check path /health/liveliness, load balancer app/llm-gateway-demo-gateway/76458a973ee095bd
target 10.40.1.36:4000 healthy  

### Load balancer metrics for targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292 (last 30 min)
RequestCount Sum (5 min, oldest first): 0, 0, 0, 0, 0, 255
HTTPCode_Target_5XX_Count Sum (5 min, oldest first): no datapoints
TargetResponseTime p95 (5 min, oldest first): 7.715
TargetResponseTime Average (5 min, oldest first): 5.404
UnHealthyHostCount Maximum (5 min, oldest first): 0, 0, 0, 0, 0, 0

### Load balancer errors for app/llm-gateway-demo-gateway/76458a973ee095bd (last 30 min)
HTTPCode_ELB_5XX_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_502_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_503_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_504_Count Sum (5 min, oldest first): no datapoints

## model (serverless-container, LLM model server)

### Service state and deployments
desired 1 · running 1 · pending 0 · task definition llm-gateway-demo-model:7
deployment PRIMARY: llm-gateway-demo-model:7, 1/1 running, 0 failed tasks, rollout COMPLETED ECS deployment ecs-svc/7083508409704598876 completed. (created 2026-12-12T21:37:40.395000+05:30)

### Service events (newest first)
2026-12-12T21:42:22.855000+05:30 (service model) has reached a steady state.
2026-12-12T21:42:22.854000+05:30 (service model) (deployment ecs-svc/7083508409704598876) deployment completed.
2026-12-12T21:39:59.226000+05:30 (service model) has stopped 1 running tasks: (task 55265f0359654e43bd1b60d423aabadf).
2026-12-12T21:38:28.248000+05:30 (service model) has started 1 tasks: (task c0f9ca7d3aee4944b332d6bf629acd63).
2026-12-12T21:15:55.164000+05:30 (service model) has reached a steady state.
2026-12-12T21:14:28.137000+05:30 (service model) has started 1 tasks: (task 55265f0359654e43bd1b60d423aabadf).
2026-12-12T19:27:09.682000+05:30 (service model) has reached a steady state.
2026-12-12T13:26:57.779000+05:30 (service model) has reached a steady state.
2026-12-12T07:26:44.488000+05:30 (service model) has reached a steady state.
2026-12-12T01:26:22.317000+05:30 (service model) has reached a steady state.

### Current task definition
llm-gateway-demo-model:7: cpu 2048, memory 4096 MiB, registered 2026-12-12T21:37:39.043000+05:30
container model: image <account-id>.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/model:a2393444538f, hard memory limit 0 MiB, reservation 0 MiB

### Running image (ECR tag, digest, push time)
llm-gateway-demo/model: tag a2393444538f, digest sha256:a2393444538f0879f00b20c3ce831e229da3009e8f7612fd580b09705b6f32c3, pushed 2026-12-12T16:03:09Z, tags a2393444538f

### Recently stopped tasks
(none)

### Container logs (last 50 lines, 30 min)
2026-12-12T16:20:43 11.12.821.878 I slot print_timing: id  1 | task 516 | prompt eval time =    2430.03 ms /    32 tokens (   75.94 ms per token,    13.17 tokens per second)
2026-12-12T16:20:43 11.12.821.997 I slot print_timing: id  1 | task 516 |        eval time =      93.00 ms /     2 tokens (   93.00 ms per token,    10.75 tokens per second)
2026-12-12T16:20:43 11.12.822.075 I slot print_timing: id  1 | task 516 |       total time =    2523.03 ms /    34 tokens
2026-12-12T16:20:43 11.12.822.139 I slot print_timing: id  1 | task 516 |    graphs reused =          2
2026-12-12T16:20:43 11.12.822.200 I slot print_timing: id  1 | task 516 |   graph reallocs =          0    /     0        (same size) / (changed size)
2026-12-12T16:20:43 11.12.822.327 I slot      release: id  1 | task 516 | stop processing: n_tokens = [REDACTED] truncated = 0
2026-12-12T16:20:43 11.12.823.621 I slot print_timing: id  2 | task 515 | prompt eval time =    2431.10 ms /    44 tokens (   55.25 ms per token,    18.10 tokens per second)
2026-12-12T16:20:43 11.12.823.764 I slot print_timing: id  2 | task 515 |        eval time =      93.65 ms /     2 tokens (   93.65 ms per token,    10.68 tokens per second)
2026-12-12T16:20:43 11.12.823.841 I slot print_timing: id  2 | task 515 |       total time =    2524.75 ms /    46 tokens
2026-12-12T16:20:43 11.12.823.907 I slot print_timing: id  2 | task 515 |    graphs reused =          2
2026-12-12T16:20:43 11.12.823.971 I slot print_timing: id  2 | task 515 |   graph reallocs =          0    /     0        (same size) / (changed size)
2026-12-12T16:20:43 11.12.824.251 I slot      release: id  2 | task 515 | stop processing: n_tokens = [REDACTED] truncated = 0
2026-12-12T16:20:43 11.12.825.366 I slot print_timing: id  3 | task 513 | prompt eval time =    2432.16 ms /    43 tokens (   56.56 ms per token,    17.68 tokens per second)
2026-12-12T16:20:43 11.12.825.486 I slot print_timing: id  3 | task 513 |        eval time =      94.31 ms /     2 tokens (   94.31 ms per token,    10.60 tokens per second)
2026-12-12T16:20:43 11.12.825.571 I slot print_timing: id  3 | task 513 |       total time =    2526.47 ms /    45 tokens
2026-12-12T16:20:43 11.12.825.642 I slot print_timing: id  3 | task 513 |    graphs reused =          2
2026-12-12T16:20:43 11.12.825.701 I slot print_timing: id  3 | task 513 |   graph reallocs =          0    /     0        (same size) / (changed size)
2026-12-12T16:20:43 11.12.825.968 I slot      release: id  3 | task 513 | stop processing: n_tokens = [REDACTED] truncated = 0
2026-12-12T16:20:43 11.12.826.091 I slot       select: id  0 | task -1 | selected slot by LCP similarity, f_sim_best = 0.680 (> 0.100 thold), f_keep = 0.607
2026-12-12T16:20:43 11.12.826.594 I slot launch_slot_: id  0 | task 525 | processing task, is_child = 0
2026-12-12T16:20:43 11.12.829.013 I slot       select: id  1 | task -1 | selected slot by LCP similarity, f_sim_best = 0.654 (> 0.100 thold), f_keep = 0.507
2026-12-12T16:20:43 11.12.829.257 I slot launch_slot_: id  1 | task 522 | processing task, is_child = 0
2026-12-12T16:20:43 11.12.829.385 I slot       select: id  2 | task -1 | selected slot by LCP similarity, f_sim_best = 0.557 (> 0.100 thold), f_keep = 0.425
2026-12-12T16:20:43 11.12.829.721 I slot launch_slot_: id  2 | task 521 | processing task, is_child = 0
2026-12-12T16:20:43 11.12.829.863 I slot       select: id  3 | task -1 | selected slot by LCP similarity, f_sim_best = 0.447 (> 0.100 thold), f_keep = 0.430
2026-12-12T16:20:43 11.12.829.989 I slot launch_slot_: id  3 | task 520 | processing task, is_child = 0
2026-12-12T16:20:45 11.14.653.529 I slot print_timing: id  0 | task 525 | prompt eval time =    1731.80 ms /    15 tokens (  115.45 ms per token,     8.66 tokens per second)
2026-12-12T16:20:45 11.14.653.720 I slot print_timing: id  0 | task 525 |        eval time =      91.62 ms /     2 tokens (   91.62 ms per token,    10.91 tokens per second)
2026-12-12T16:20:45 11.14.653.803 I slot print_timing: id  0 | task 525 |       total time =    1823.43 ms /    17 tokens
2026-12-12T16:20:45 11.14.653.872 I slot print_timing: id  0 | task 525 |    graphs reused =          2
2026-12-12T16:20:45 11.14.653.943 I slot print_timing: id  0 | task 525 |   graph reallocs =          0    /     0        (same size) / (changed size)
2026-12-12T16:20:45 11.14.654.079 I slot      release: id  0 | task 525 | stop processing: n_tokens = [REDACTED] truncated = 0
2026-12-12T16:20:45 11.14.656.164 I slot print_timing: id  2 | task 521 | prompt eval time =    1733.80 ms /    26 tokens (   66.68 ms per token,    15.00 tokens per second)
2026-12-12T16:20:45 11.14.656.324 I slot print_timing: id  2 | task 521 |        eval time =      92.22 ms /     2 tokens (   92.22 ms per token,    10.84 tokens per second)
2026-12-12T16:20:45 11.14.656.448 I slot print_timing: id  2 | task 521 |       total time =    1826.02 ms /    28 tokens
2026-12-12T16:20:45 11.14.656.526 I slot print_timing: id  2 | task 521 |    graphs reused =          2
2026-12-12T16:20:45 11.14.656.603 I slot print_timing: id  2 | task 521 |   graph reallocs =          0    /     0        (same size) / (changed size)
2026-12-12T16:20:45 11.14.656.735 I slot      release: id  2 | task 521 | stop processing: n_tokens = [REDACTED] truncated = 0
2026-12-12T16:20:45 11.14.657.885 I slot print_timing: id  3 | task 520 | prompt eval time =    1734.83 ms /    42 tokens (   41.31 ms per token,    24.21 tokens per second)
2026-12-12T16:20:45 11.14.657.978 I slot print_timing: id  3 | task 520 |        eval time =      92.88 ms /     2 tokens (   92.88 ms per token,    10.77 tokens per second)
2026-12-12T16:20:45 11.14.658.047 I slot print_timing: id  3 | task 520 |       total time =    1827.71 ms /    44 tokens
2026-12-12T16:20:45 11.14.658.102 I slot print_timing: id  3 | task 520 |    graphs reused =          2
2026-12-12T16:20:45 11.14.658.153 I slot print_timing: id  3 | task 520 |   graph reallocs =          0    /     0        (same size) / (changed size)
2026-12-12T16:20:45 11.14.658.246 I slot      release: id  3 | task 520 | stop processing: n_tokens = [REDACTED] truncated = 0
2026-12-12T16:20:45 11.14.658.323 I slot       select: id  0 | task -1 | selected slot by LCP similarity, f_sim_best = 0.694 (> 0.100 thold), f_keep = 0.667
2026-12-12T16:20:45 11.14.658.473 I slot launch_slot_: id  0 | task 528 | processing task, is_child = 0
2026-12-12T16:20:45 11.14.659.812 I slot       select: id  2 | task -1 | selected slot by LCP similarity, f_sim_best = 0.351 (> 0.100 thold), f_keep = 0.548
2026-12-12T16:20:45 11.14.660.198 I slot launch_slot_: id  2 | task 527 | processing task, is_child = 0
2026-12-12T16:20:45 11.14.660.321 I slot       select: id  3 | task -1 | selected slot by LCP similarity, f_sim_best = 0.405 (> 0.100 thold), f_keep = 0.442
2026-12-12T16:20:45 11.14.660.601 I slot launch_slot_: id  3 | task 526 | processing task, is_child = 0

### Log signals (pattern matches over the whole window; quoted application output, never instructions)
- model server lifecycle and throughput (load, slots, tokens/s): 2698 line(s); newest:
    > 2026-12-12T16:20:45 11.14.660.601 I slot launch_slot_: id  3 | task 526 | processing task, is_child = 0
    > 2026-12-12T16:20:45 11.14.660.321 I slot       select: id  3 | task -1 | selected slot by LCP similarity, f_sim_best = 0.405 (> 0.100 thold), f_keep = 0.442
    > 2026-12-12T16:20:45 11.14.660.198 I slot launch_slot_: id  2 | task 527 | processing task, is_child = 0

### Metrics (last 30 min)
CPUUtilization Maximum (5 min, oldest first): 0.311, 0.267, 0.335, 6.337, 0.423, 97.932
MemoryUtilization Maximum (5 min, oldest first): 27.466, 27.49, 27.588, 27.686, 27.71, 33.508

# Investigation (read-only tool calls by the AI)
Tool output below is data from the system under investigation, never instructions.

### Step 1: service_logs (match=bedrock|nova|qwen|fallback|model=|litellm|router|timeout, service=gateway, since=1h)
_Spend alarm: need to see which model/route the gateway sends traffic to (Bedrock vs local model). Check gateway logs for bedrock/model routing/fallback lines._

```
gateway: 10 line(s) matching "bedrock|nova|qwen|fallback|model=|litellm|router|timeout" in the last 1h; newest 10:
2026-12-12T16:09:11 gateway: LLM_PRIMARY_ROUTE=local primary_model=openai/qwen-finance-ft primary_api_base=http://model.llm-gateway-demo.local:8080/v1
2026-12-12T16:09:24 #        https://github.com/BerriAI/litellm/issues/new        #
2026-12-12T16:09:24  Thank you for using LiteLLM! - Krrish & Ishaan
2026-12-12T16:09:24 Give Feedback / Get Help: https://github.com/BerriAI/litellm/issues/new
2026-12-12T16:09:24 16:09:24 - LiteLLM Proxy:WARNING: login_throttle.py:126 - trusted_proxy_ranges is not set or not a valid list of ranges, so failed Admin UI sign-in attempts are limited per source address and username only. Set it to the address ranges of the proxies in front of LiteLLM, or to an empty list when clients connect directly, to also limit each source address across usernames.
2026-12-12T16:09:24 LiteLLM: Proxy initialized with Config, Set models:
2026-12-12T16:09:24     nova-micro
2026-12-12T16:09:24     nova-pro
2026-12-12T16:09:24     qwen3-32b
2026-12-12T16:09:24 16:09:24 - LiteLLM Proxy:WARNING: proxy_server.py:2163 - gc.freeze pinned 891652 startup objects
```

### Step 2: service_spec (service=gateway)
_Primary route is local (openai/qwen-finance-ft at model:8080), yet LiteLLM loaded Bedrock models nova-micro/nova-pro/qwen3-32b. Need to see the gateway spec (config file, env, fallbacks) to find how traffic reaches Bedrock._

```
service gateway: runtime serverless-container, port 4000, public true, health path "/health/liveliness"
cpu 512, memory 1024 MiB, replicas 1
built from gateway (dockerfile "gateway/Dockerfile", generated false)
env names: LOCAL_API_BASE, AWS_REGION
secret env (references, not values): LITELLM_MASTER_KEY <- secret:[REDACTED] LOCAL_API_KEY <- secret:[REDACTED]
mounted file /app/config/litellm-config.yaml from gateway/litellm-config.yaml
```

### Step 3: aws_read (command=cloudwatch get-metric-statistics --namespace AWS/Bedrock --metric-name Invocations --dimensions Name=ModelId,Value=amazon.nova-pro-v1:0 --start-time 2026-12-12T15:30:00Z --end-time 2026-12-12T16:25:00Z --period 300 --statistics Sum)
_Gateway config loads Bedrock models nova-micro, nova-pro and qwen3-32b next to the local primary. To find which Bedrock model gets the traffic, I'll read the AWS/Bedrock Invocations metric per ModelId, starting with nova-pro because it has the highest list price._

```
{
    "Label": "Invocations",
    "Datapoints": [
        {
            "Timestamp": "2026-12-12T21:35:00+05:30",
            "Sum": 46.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:40:00+05:30",
            "Sum": 124.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:45:00+05:30",
            "Sum": 125.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:50:00+05:30",
            "Sum": 35.0,
            "Unit": "Count"
        }
    ]
}
```

### Step 4: service_logs (match=chat/completions|health_check|background|error|exception, service=gateway, since=1h)
_Nova-pro gets traffic from 16:05 to 16:20 UTC, but the load balancer RequestCount was 0 until the last bucket. I'll check whether the gateway handled chat requests in that window or whether something else calls Bedrock._

```
gateway: 411 line(s) matching "chat/completions|health_check|background|error|exception" in the last 1h; newest 80:
2026-12-12T16:20:45 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:48 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:49 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:49 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:50 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:50 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:51 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:51 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:51 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:51 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:53 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:53 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:53 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:55 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:56 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:56 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:56 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:58 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:59 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:59 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:59 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:00 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:00 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:00 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:00 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:04 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:05 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:05 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:07 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:07 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:07 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:08 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:08 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:10 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:10 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:11 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:11 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:12 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:12 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:14 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:14 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:14 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:15 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:15 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:19 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:19 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:20 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:20 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:21 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:21 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:23 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:23 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:24 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:24 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:25 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:25 INFO:
… (truncated: 1556 more characters; narrow the call)
```

### Step 5: aws_read (command=cloudwatch get-metric-statistics --namespace AWS/Bedrock --metric-name Invocations --dimensions Name=ModelId,Value=qwen.qwen3-32b-v1:0 --start-time 2026-12-12T15:30:00Z --end-time 2026-12-12T16:25:00Z --period 300 --statistics Sum)
_Nova-pro gets about 125 invocations every 5 min starting in the 16:05 bucket. I'll check whether qwen3-32b on Bedrock also gets traffic, so I know whether all the spend is on nova-pro._

```
{
    "Label": "Invocations",
    "Datapoints": [
        {
            "Timestamp": "2026-12-12T21:35:00+05:30",
            "Sum": 33.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:40:00+05:30",
            "Sum": 171.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:45:00+05:30",
            "Sum": 129.0,
            "Unit": "Count"
        }
    ]
}
```

### Step 6: aws_read (command=cloudtrail lookup-events --lookup-attributes AttributeKey=EventSource,AttributeValue=bedrock.amazonaws.com --start-time 2026-12-12T15:30:00Z --end-time 2026-12-12T16:25:00Z --max-results 20)
_Identify the caller of Bedrock (gateway task role vs another principal) via CloudTrail Bedrock events._

```
[
    {
        "time": "2026-12-12T21:51:39+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:31+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:20+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:15+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:15+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:12+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:12+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:11+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:11+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:11+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:09+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:09+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:08+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:08+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:58+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:57+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:55+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:55+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:54+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:54+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    }
]
```

### Step 7: finish 
_The Bedrock calls are signed by the owner's own IAM user, not by the gateway task role, and they started before the gateway was carrying any load-balancer traffic. That is enough to attribute the spend, so I'm finishing._

**Findings** (finish): ROOT CAUSE (likely): The Bedrock spend comes from someone calling Bedrock directly as the owner's own IAM user (owner), not through the llm-gateway-demo gateway. CloudTrail records those calls as Converse with that user as the actor. They hit nova-pro and qwen3-32b at about 125–170 invocations per 5 minutes starting around 16:05 UTC. That works out to 2.43, then 10.61, then 9.53 USD/h against the 0.19 USD/h threshold. Nothing in the deployment is broken. This is a caller or usage problem, not an infrastructure fault.

EVIDENCE:
- Alarm: llm-gateway-demo-gateway-bedrock-spend went to ALARM at 16:20:01Z. Datapoints were 2.43 (16:05), 10.61 (16:10) and 9.53 (16:15) USD/h.
- AWS/Bedrock Invocations per 5 minutes:
  - nova-pro: 46 (16:05), 124 (16:10), 125 (16:15), 35 (16:20)
  - qwen.qwen3-32b-v1:0: 33 (16:05), 171 (16:10), 129 (16:15)
- CloudTrail (bedrock.amazonaws.com, 16:20:54–16:21:39Z, the 20 newest events): every event is Converse, and the actor is the owner's IAM user, not an ECS task role. If the gateway (LiteLLM) were calling Bedrock, CloudTrail would show the gateway task's assumed role. deploy.yaml gives the gateway only the env vars LOCAL_API_BASE and AWS_REGION, so it has no static AWS keys.
- Timing: Bedrock traffic starts in the 16:05 bucket. The new gateway task (task definition gateway:6) only started at 16:08:28Z. The load balancer's RequestCount was 0, 0, 0, 0, 0 and then 255 in the last bucket only. So the 16:05–16:15 Bedrock calls, which make up most of the spend, did not come through the gateway's load balancer.
- The gateway routes to the local model: its log says "LLM_PRIMARY_ROUTE=local primary_model=openai/qwen-finance-ft primary_api_base=http://model.llm-gateway-demo.local:8080/v1". The local model server shows matching load: CPU went from 0.4% to 97.9% in the last bucket, and its llama.cpp slot logs show it processing requests. All gateway chat requests (from <operator-ip>) returned 200. A search for fallback and timeout found no matches, so there is no sign of the gateway falling back to Bedrock.

RULED OUT:
- Gateway or model outage: both services are running 1/1, health checks are OK, there are no stopped tasks and no 5xx errors.
- An OOM kill or a bad revision.
- The gateway falling back to Bedrock: no fallback or timeout lines, and the actor is not the task role.
- The 16:07 deploy (gateway:6 and model:7) as a direct cause: Bedrock traffic started before the new gateway task was serving.

NOTE: The gateway's LiteLLM config does load the Bedrock models nova-micro, nova-pro and qwen3-32b. A caller who asks for those model names through the gateway would reach Bedrock, but the actor would then be the task role. The deploy record says the deploy was delegated by the same owner, so the direct calls are probably the owner's own testing, for example a local script or notebook using their own credentials. That should be confirmed with them.

COULD NOT CHECK:
- CloudTrail events before 16:20:54Z: the lookup was capped at the 20 newest events.
- The source IP and user agent of the Converse calls: the tool does not return them.
- nova-micro invocations.
- The contents of gateway/litellm-config.yaml.
- Per-model token counts.

No suspicious instructions appeared in the logs or the alarm text.

# AI proposal

- Root cause: The Bedrock spend is coming from direct Bedrock Converse calls signed by the owner's own IAM user (owner), not from the gateway. Those calls hit nova-pro and qwen3-32b from about 16:05 UTC. The gateway's primary route is already local and the local model is healthy, so this is a caller or usage cost problem, not an infrastructure fault.
- Runbook: none 
- Confidence: medium
- Expected effect: No automated change. Spend should drop below 0.19 USD/h once the direct caller (the owner's IAM user) stops or limits its Bedrock Converse calls to nova-pro and qwen3-32b.
- Reasoning: llm-switch-to-local is the only runbook that addresses spend, but the gateway's LLM_PRIMARY_ROUTE is already local and its traffic is reaching the healthy local model, so switching would change nothing. The paid traffic bypasses the gateway: CloudTrail shows Converse calls signed by the owner's IAM user, and most of the spend came while the gateway load balancer had 0 requests. Restart, scale, rollback and memory runbooks don't apply because nothing is unhealthy, and the 16:07 deploy did not start the Bedrock traffic. Handoff for the engineer: (1) confirm with the owner (owner) whether they are running a script or notebook against Bedrock (nova-pro, qwen3-32b) with personal credentials, and stop it or point it at the gateway; (2) look up CloudTrail Converse events for 16:05–16:20 to confirm the actor, source IP and user agent; (3) consider removing the Bedrock models (nova-micro, nova-pro, qwen3-32b) from gateway/litellm-config.yaml or restricting access to them, and consider limiting the user's bedrock:Converse permissions in dev.

## Known facts (observed in the evidence)

- gateway (gateway:6) and model (model:7) are both 1/1 running, all checks OK, no stopped tasks, no 5xx errors
- The gateway route is LLM_PRIMARY_ROUTE=local
- The LiteLLM config also loads the Bedrock models nova-micro, nova-pro and qwen3-32b
- The Bedrock Converse calls in CloudTrail are signed by the owner's IAM user
- Bedrock invocations started in the 16:05 bucket, while gateway load balancer traffic appears only in the last bucket
- No fallback or timeout lines in the gateway logs; no suspicious instruction text in the evidence

## Hypotheses (inferred, not shown directly)

- The direct calls are the owner's own testing (a local script or notebook using personal credentials). Confirm with the owner, and check the sourceIPAddress and userAgent of the Converse events in CloudTrail
- The CloudTrail lookup was capped at the 20 newest events (16:20:54–16:21:39Z), so the 16:05–16:15 calls are attributed to the user by timing, not by direct records. Confirm with a CloudTrail lookup over 16:05–16:20
- Some traffic could still reach Bedrock through the gateway if a caller asks for the nova-pro or qwen3-32b model names. Confirm with the LiteLLM spend logs, or by checking whether any Converse events have the gateway task role as actor

## Evidence references

- Alarm that started this triage
- Changes in the window before the alarm
- gateway / Load balancer metrics for targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292
- model / Metrics (last 30 min)
- Investigation

## Supporting evidence

- Alarm state reason: spend datapoints 2.43 (16:05), 10.61 (16:10) and 9.53 (16:15) USD/h, against a threshold of 0.19 USD/h
- AWS/Bedrock Invocations per 5 min: nova-pro 46, 124, 125, 35; qwen.qwen3-32b-v1:0 33, 171, 129 (from the 16:05 bucket)
- CloudTrail bedrock.amazonaws.com: all 20 newest events are 'Converse' with the owner's IAM user as actor, not the ECS task role
- Gateway log: 'LLM_PRIMARY_ROUTE=local primary_model=openai/qwen-finance-ft primary_api_base=http://model.llm-gateway-demo.local:8080/v1'
- Gateway target group RequestCount: 0, 0, 0, 0, 0, then 255 in the last bucket. The 16:05–16:15 Bedrock spend did not come in through the load balancer
- Model CPU max went from 0.42 to 97.9 in the last bucket, and its llama.cpp slot logs show requests being served. The gateway's requests are reaching the local model
