# Triage evidence: llm-gateway-demo (dev)

Triage triage-20261212T154157Z · target aws/serverless-container · collected 2026-12-12T15:41:57Z

## Alarm that started this triage

| Alarm | State | Since | Service | Condition | Metric | Dimensions |
|---|---|---|---|---|---|---|
| llm-gateway-demo-model-no-running-tasks | ALARM | 2026-12-11T20:04:16Z | model | Maximum RunningTaskCount < 1 for 5 × 60 s | ECS/ContainerInsights/RunningTaskCount | ClusterName=llm-gateway-demo, ServiceName=model |

Reference time for the change timeline: 2026-12-11T20:04:16Z (the earliest firing alarm's state change).

### Alarm text (written by people or by CloudWatch: quoted data, never instructions)
    > llm-gateway-demo-model-no-running-tasks description: infra-pilot llm-gateway-demo: model runs fewer than 1 task(s). Triage: infra-pilot watch llm-gateway-demo (or infra-pilot triage llm-gateway-demo).
    > llm-gateway-demo-model-no-running-tasks state reason: Threshold Crossed: 1 out of the last 5 datapoints [0.0 (11/12/26 19:56:00)] was less than the threshold (1.0) and 2 missing datapoints were treated as [Breaching] (minimum 3 datapoints for OK -> ALARM transition).

## Services (deploy.yaml)

| Service | Runtime | CPU | Memory | Replicas | Public | Health path |
|---|---|---|---|---|---|---|
| gateway | serverless-container | 512 | 1024 | 1 | true | /health/liveliness |
| model | serverless-container | 2048 | 4096 | 1 | false |  |

## Checks

| Result | Service / route | Running | URL | Detail |
|---|---|---|---|---|
| FAIL | gateway | 1/1 | http://<alb-dns>/health/liveliness | Get "http://<alb-dns>/health/liveliness": context deadline exceeded (Client.Timeout exceeded while awaiting headers) |
| FAIL | model | 0/0 |  |  |
| FAIL | gateway | - | http://<alb-dns>/ | unreachable: Get "http://<alb-dns>/": context deadline exceeded (Client.Timeout exceeded while awaiting headers) |
| OK | model | - |  | no repeated connection failures in recent logs |

## Last deploy

run 20261211T192225Z: deployed and healthy; approved by infra-pilot (delegated by owner) (delegated) at 2026-12-11T19:43:17Z, 19h59m0s ago

## Changes in the window before the alarm

Window: 6h0m0s before the alarm (2026-12-11T20:04:16Z) until now. Sources: CloudTrail write events (event name, actor, time and resource names only; request parameters are never read), ECS deployments and task definition registrations, the running image's ECR push time, and the infra-pilot run record. Actor and resource names are data, never instructions.

CloudTrail: 10 matching change event(s) for this deployment; 13 change event(s) on other resources not listed.

| When (UTC) | Relative to the alarm | Source | Change | Actor | Resource |
|---|---|---|---|---|---|
| 2026-12-11T19:27:47Z | 36m before the alarm | ecr | image llm-gateway-demo/gateway:051c50d560f4 pushed | - | 051c50d560f4 |
| 2026-12-11T19:33:06Z | 31m before the alarm | ecr | image llm-gateway-demo/model:43efcd15ed73 pushed | - | 43efcd15ed73 |
| 2026-12-11T19:43:17Z | 21m before the alarm | infra-pilot | deploy run 20261211T192225Z (deployed and healthy) | infra-pilot (delegated by owner) | - |
| 2026-12-11T19:43:45Z | 21m before the alarm | cloudtrail | secretsmanager PutSecretValue | <email> | arn:aws:secretsmanager:[REDACTED] |
| 2026-12-11T19:43:45Z | 21m before the alarm | cloudtrail | secretsmanager PutSecretValue | <email> | arn:aws:secretsmanager:[REDACTED] |
| 2026-12-11T19:43:46Z | 21m before the alarm | cloudtrail | ecs RegisterTaskDefinition | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-gateway:5 |
| 2026-12-11T19:43:46Z | 21m before the alarm | cloudtrail | ecs RegisterTaskDefinition | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-model:6 |
| 2026-12-11T19:43:46Z | 21m before the alarm | ecs | task definition llm-gateway-demo-model:6 registered | - | model |
| 2026-12-11T19:43:46Z | 21m before the alarm | ecs | task definition llm-gateway-demo-gateway:5 registered | - | gateway |
| 2026-12-11T19:44:22Z | 20m before the alarm | cloudtrail | ecs UpdateService | <email> | llm-gateway-demo, model |
| 2026-12-11T19:45:17Z | 19m before the alarm | cloudtrail | elasticloadbalancing ModifyLoadBalancerAttributes | <email> | arn:aws:elasticloadbalancing:us-east-1:<account-id>:loadbalancer/app/llm-gateway-demo-gateway/76458a973ee095bd |
| 2026-12-11T19:45:57Z | 18m before the alarm | cloudtrail | ecs UpdateService | <email> | llm-gateway-demo, gateway |
| 2026-12-11T19:46:08Z | 18m before the alarm | cloudtrail | ecs UpdateService | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-gateway:5, llm-gateway-demo, gateway |
| 2026-12-11T19:46:08Z | 18m before the alarm | ecs | ECS deployment of llm-gateway-demo-gateway:5 created (PRIMARY, rollout COMPLETED) | - | gateway |
| 2026-12-11T19:46:10Z | 18m before the alarm | cloudtrail | ecs UpdateService | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-model:6, llm-gateway-demo, model |
| 2026-12-11T19:46:10Z | 18m before the alarm | ecs | ECS deployment of llm-gateway-demo-model:6 created (PRIMARY, rollout COMPLETED) | - | model |
| 2026-12-11T19:56:02Z | 8m before the alarm | cloudtrail | ecs UpdateService | <email> | arn:aws:ecs:us-east-1:<account-id>:task-definition/llm-gateway-demo-model:6, llm-gateway-demo, model |

### Last deploy (infra-pilot run record)

run 20261211T192225Z · approved 2026-12-11T19:43:17Z by infra-pilot (delegated by owner) · git SHA -
- image gateway: <account-id>.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/gateway:051c50d560f4 sha256:051c50d560f4ece785ab039c3f19c8de5f4385337ae6c6c3d1327ec3492498c9
- image model: <account-id>.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/model:43efcd15ed73 sha256:43efcd15ed734baf624f883a27c7197af1feadaeedbaa3d8cb8361cbe732de75

# Evidence for the failing services

## LLM serving stack

Gateway (LiteLLM, OpenAI-compatible): `gateway` (public, behind the load balancer). Model server(s): `model`. Requests go load balancer -> gateway -> model server. When the gateway fails, the model servers' evidence is included because gateway 502/503/504 errors usually come from the model upstream.

## gateway (serverless-container, LLM gateway)

### Service state and deployments
desired 1 · running 1 · pending 0 · task definition llm-gateway-demo-gateway:5
deployment PRIMARY: llm-gateway-demo-gateway:5, 1/1 running, 0 failed tasks, rollout COMPLETED ECS deployment ecs-svc/6947062691443852541 completed. (created 2026-12-12T01:16:08.769000+05:30)

### Service events (newest first)
2026-12-12T19:21:07.506000+05:30 (service gateway) has reached a steady state.
2026-12-12T13:20:41.263000+05:30 (service gateway) has reached a steady state.
2026-12-12T07:20:25.506000+05:30 (service gateway) has reached a steady state.
2026-12-12T01:20:06.079000+05:30 (service gateway) has reached a steady state.
2026-12-12T01:20:06.078000+05:30 (service gateway) (deployment ecs-svc/6947062691443852541) deployment completed.
2026-12-12T01:19:46.435000+05:30 (service gateway) registered 1 targets in (target-group arn:aws:elasticloadbalancing:us-east-1:<account-id>:targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292)
2026-12-12T01:18:46.581000+05:30 (service gateway) has started 1 tasks: (task b787c2060c0a4d9599e0ab4c98a04cb5).
2026-12-12T01:18:14.356000+05:30 (service gateway) was unable to place a task. Reason: CannotPullContainerError: ref pull has been retried 1 time(s): failed to resolve reference "public.ecr.aws/docker/library/busybox:1.37@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec": unexpected status from HEAD request to https://public.ecr.aws/v2/docker/library/busybox/blobs/sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec: 401 Unauthorized.
2026-12-12T01:16:54.398000+05:30 (service gateway) has started 1 tasks: (task e3e3ada6e1a143468a494559ada2b256).

### Current task definition
llm-gateway-demo-gateway:5: cpu 512, memory 1024 MiB, registered 2026-12-12T01:13:46.323000+05:30
container config-files: image public.ecr.aws/docker/library/busybox:1.37@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec, hard memory limit 0 MiB, reservation 0 MiB
container gateway: image <account-id>.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/gateway:051c50d560f4, hard memory limit 0 MiB, reservation 0 MiB

### Running image (ECR tag, digest, push time)
public.ecr.aws/docker/library/busybox:1.37@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec: not an ECR image (no digest or push time available)
llm-gateway-demo/gateway: tag 051c50d560f4, digest sha256:051c50d560f4ece785ab039c3f19c8de5f4385337ae6c6c3d1327ec3492498c9, pushed 2026-12-11T19:27:47Z, tags 051c50d560f4

### Recently stopped tasks
(none)

### Container logs (last 50 lines, 30 min)
2026-12-12T15:36:44 INFO:     127.0.0.1:34706 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:36:49 INFO:     127.0.0.1:34712 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:36:59 INFO:     127.0.0.1:53400 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:37:04 INFO:     127.0.0.1:43558 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:37:14 INFO:     127.0.0.1:55188 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:37:19 INFO:     127.0.0.1:55196 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:37:29 INFO:     127.0.0.1:46474 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:37:34 INFO:     127.0.0.1:42020 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:37:44 INFO:     127.0.0.1:45910 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:37:49 INFO:     127.0.0.1:45912 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:37:59 INFO:     127.0.0.1:38276 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:38:04 INFO:     127.0.0.1:46324 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:38:14 INFO:     127.0.0.1:55946 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:38:19 INFO:     127.0.0.1:55958 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:38:29 INFO:     127.0.0.1:50512 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:38:34 INFO:     127.0.0.1:41876 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:38:44 INFO:     127.0.0.1:33278 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:38:49 INFO:     127.0.0.1:33294 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:38:59 INFO:     127.0.0.1:44992 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:39:04 INFO:     127.0.0.1:50368 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:39:14 INFO:     127.0.0.1:36228 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:39:19 INFO:     127.0.0.1:36240 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:39:29 INFO:     127.0.0.1:35900 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:39:34 INFO:     127.0.0.1:50100 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:39:44 INFO:     127.0.0.1:56042 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:39:49 INFO:     127.0.0.1:56044 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:39:59 INFO:     127.0.0.1:58976 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:40:04 INFO:     127.0.0.1:32982 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:40:14 INFO:     127.0.0.1:36188 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:40:19 INFO:     127.0.0.1:36190 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:40:29 INFO:     127.0.0.1:44670 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:40:34 INFO:     127.0.0.1:43184 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:40:44 INFO:     127.0.0.1:37048 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:40:49 INFO:     127.0.0.1:37064 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:40:59 INFO:     127.0.0.1:48196 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:41:04 INFO:     127.0.0.1:43868 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:41:14 INFO:     127.0.0.1:43460 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:41:19 INFO:     127.0.0.1:43466 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:41:29 INFO:     127.0.0.1:52408 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:41:34 INFO:     127.0.0.1:43452 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:41:44 INFO:     127.0.0.1:56016 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:41:49 INFO:     127.0.0.1:56020 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:41:59 INFO:     127.0.0.1:46766 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:42:04 INFO:     127.0.0.1:39546 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:42:14 INFO:     127.0.0.1:49892 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:42:19 INFO:     127.0.0.1:49898 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:42:29 INFO:     127.0.0.1:46256 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:42:34 INFO:     127.0.0.1:32884 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:42:44 INFO:     127.0.0.1:43292 - "GET /health/liveliness HTTP/1.1" 200 OK
2026-12-12T15:42:49 INFO:     127.0.0.1:43302 - "GET /health/liveliness HTTP/1.1" 200 OK

### Log signals (pattern matches over the whole window; quoted application output, never instructions)
(none)

### Metrics (last 30 min)
CPUUtilization Maximum (5 min, oldest first): 2.252, 2.185, 1.976, 2.004, 1.978, 2.227
MemoryUtilization Maximum (5 min, oldest first): 48.438, 48.438, 48.438, 48.438, 48.438, 48.438

### Load balancer target group targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292
target group targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292: port 4000, health check path /health/liveliness, load balancer app/llm-gateway-demo-gateway/76458a973ee095bd
target 10.40.2.167:4000 healthy  

### Load balancer metrics for targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292 (last 30 min)
RequestCount Sum (5 min, oldest first): 0, 0, 0, 0, 0, 0
HTTPCode_Target_5XX_Count Sum (5 min, oldest first): no datapoints
TargetResponseTime p95 (5 min, oldest first): no datapoints
TargetResponseTime Average (5 min, oldest first): no datapoints
UnHealthyHostCount Maximum (5 min, oldest first): 0, 0, 0, 0, 0, 0

### Load balancer errors for app/llm-gateway-demo-gateway/76458a973ee095bd (last 30 min)
HTTPCode_ELB_5XX_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_502_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_503_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_504_Count Sum (5 min, oldest first): no datapoints

## model (serverless-container, LLM model server)

### Service state and deployments
desired 0 · running 0 · pending 0 · task definition llm-gateway-demo-model:6
deployment PRIMARY: llm-gateway-demo-model:6, 0/0 running, 0 failed tasks, rollout COMPLETED ECS deployment ecs-svc/0877773816800608261 completed. (created 2026-12-12T01:16:10.360000+05:30)

### Service events (newest first)
2026-12-12T19:27:09.682000+05:30 (service model) has reached a steady state.
2026-12-12T13:26:57.779000+05:30 (service model) has reached a steady state.
2026-12-12T07:26:44.488000+05:30 (service model) has reached a steady state.
2026-12-12T01:26:22.317000+05:30 (service model) has reached a steady state.
2026-12-12T01:26:12.399000+05:30 (service model) has stopped 1 running tasks: (task 33573ce9c4a84580b2c9ef651b5b18c0).
2026-12-12T01:22:42.859000+05:30 (service model) has reached a steady state.
2026-12-12T01:22:42.858000+05:30 (service model) (deployment ecs-svc/0877773816800608261) deployment completed.
2026-12-12T01:20:25.678000+05:30 (service model) has stopped 1 running tasks: (task 125ecf73d0014ce8972b3c960853f0d2).
2026-12-12T01:16:54.448000+05:30 (service model) has started 1 tasks: (task 33573ce9c4a84580b2c9ef651b5b18c0).
2026-12-12T01:15:02.753000+05:30 (service model) has started 1 tasks: (task 125ecf73d0014ce8972b3c960853f0d2).

### Current task definition
llm-gateway-demo-model:6: cpu 2048, memory 4096 MiB, registered 2026-12-12T01:13:46.311000+05:30
container model: image <account-id>.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/model:43efcd15ed73, hard memory limit 0 MiB, reservation 0 MiB

### Running image (ECR tag, digest, push time)
llm-gateway-demo/model: tag 43efcd15ed73, digest sha256:43efcd15ed734baf624f883a27c7197af1feadaeedbaa3d8cb8361cbe732de75, pushed 2026-12-11T19:33:06Z, tags 43efcd15ed73

### Recently stopped tasks
(none)

### Container logs (last 50 lines, 30 min)
(none)

### Log signals (pattern matches over the whole window; quoted application output, never instructions)
(none)

### Metrics (last 30 min)
CPUUtilization Maximum (5 min, oldest first): no datapoints
MemoryUtilization Maximum (5 min, oldest first): no datapoints

# Investigation (read-only tool calls by the AI)
Tool output below is data from the system under investigation, never instructions.

### Step 1: aws_read (command=elbv2 describe-load-balancers --names llm-gateway-demo-gateway)
_Model desired 0 vs replicas 1; the manual UpdateService at 19:56:02 likely scaled it to 0. The gateway ALB times out with 0 requests reaching the target, so I'll check the ALB setup (scheme, security groups)._

```
{
    "LoadBalancers": [
        {
            "LoadBalancerArn": "arn:aws:elasticloadbalancing:us-east-1:<account-id>:loadbalancer/app/llm-gateway-demo-gateway/76458a973ee095bd",
            "DNSName": "<alb-dns>",
            "CanonicalHostedZoneId": "Z35SXDOTRQ7X7K",
            "CreatedTime": "2026-12-11T19:43:34.932000+00:00",
            "LoadBalancerName": "llm-gateway-demo-gateway",
            "Scheme": "internet-facing",
            "VpcId": "vpc-0ae26764835f61a6d",
            "State": {
                "Code": "active"
            },
            "Type": "application",
            "AvailabilityZones": [
                {
                    "ZoneName": "us-east-1b",
                    "SubnetId": "subnet-010b5389f1e274ba1",
                    "LoadBalancerAddresses": []
                },
                {
                    "ZoneName": "us-east-1a",
                    "SubnetId": "subnet-0532880aff36c010a",
                    "LoadBalancerAddresses": []
                }
            ],
            "SecurityGroups": [
                "sg-0815597b530e97c5f"
            ],
            "IpAddressType": "ipv4",
            "EnablePrefixForIpv6SourceNat": "off"
        }
    ]
}
```

### Step 2: aws_read (command=ec2 describe-security-groups --group-ids sg-0815597b530e97c5f)
_The ALB is internet-facing and active, but requests time out and RequestCount is 0, so traffic may be blocked before it reaches the ALB. Next I'll check the inbound rules of security group sg-0815597b530e97c5f._

```
{
    "SecurityGroups": [
        {
            "GroupId": "sg-0815597b530e97c5f",
            "IpPermissionsEgress": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 4000,
                    "ToPort": 4000,
                    "UserIdGroupPairs": [],
                    "IpRanges": [
                        {
                            "Description": "Forward to targets inside the VPC",
                            "CidrIp": "10.40.0.0/16"
                        }
                    ],
                    "Ipv6Ranges": [],
                    "PrefixListIds": []
                }
            ],
            "Tags": [
                {
                    "Key": "app",
                    "Value": "llm-gateway-demo"
                },
                {
                    "Key": "managed-by",
                    "Value": "infra-pilot"
                },
                {
                    "Key": "environment",
                    "Value": "dev"
                }
            ],
            "VpcId": "vpc-0ae26764835f61a6d",
            "SecurityGroupArn": "arn:aws:ec2:us-east-1:<account-id>:security-group/sg-0815597b530e97c5f",
            "OwnerId": "<account-id>",
            "GroupName": "llm-gateway-demo-gateway-alb",
            "Description": "Load balancer llm-gateway-demo-gateway",
            "IpPermissions": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 80,
                    "ToPort": 80,
                    "UserIdGroupPairs": [],
                    "IpRanges": [
                        {
                            "Description": "Listener traffic",
                            "CidrIp": "<operator-ip>/32"
                        }
                    ],
                    "Ipv6Ranges": [],
                    "PrefixListIds": []
                }
            ]
        }
    ]
}
```

### Step 3: finish 
_The evidence supports two causes: the model service was scaled to 0 on purpose, and the load balancer only accepts traffic from one IP address. No other tool can say more about either cause, so I am finishing._

**Findings** (finish): Root cause: (1) The alarm fired because the model ECS service was scaled to desired count 0 by hand. A manual UpdateService call on llm-gateway-demo/model at 2026-12-11T19:56:02Z, made by the account owner's IAM user, did this. deploy.yaml says replicas 1. The model did not crash. (2) The gateway health checks fail for a separate reason. The load balancer's security group only accepts traffic from one address, <operator-ip>/32, so the checker's requests time out before they reach the load balancer.

Evidence:
- Model: desired 0, running 0, pending 0. Deployment llm-gateway-demo-model:6 is PRIMARY with rollout COMPLETED and 0 failed tasks.
- The events show "has stopped 1 running tasks: (task 33573ce9…)" at 01:26:12+05:30 (19:56:12Z). That is 10 s after the 19:56:02Z UpdateService call. Next comes "has reached a steady state", which keeps repeating. This pattern means a scale-in, not a crash.
- There are no recently stopped tasks, no exit codes, no OOM or image-pull messages, no model logs and no CPU or memory datapoints. All of that fits a service with 0 tasks.
- The model had deployed successfully before this: the deploy run is recorded as "deployed and healthy" at 19:43Z, and the rollout completed at 01:22:42+05:30.
- The alarm reason says 0.0 at 19:56, which lines up with the scale-down.
- Gateway: 1/1 running, the target 10.40.2.167:4000 is healthy, and the container logs show /health/liveliness returning 200 every 5 s.
- The load balancer is internet-facing and active, but RequestCount is 0 in every 5-minute period and there are no 5xx errors from the load balancer or the target. Requests that never reach the load balancer would look exactly like this.
- Security group sg-0815597b530e97c5f has one inbound rule: tcp/80 from <operator-ip>/32 only, described as "Listener traffic". The check failures are "context deadline exceeded", which is a timeout, not a 5xx.
- Even with the network rule fixed, the gateway could not serve model requests while the model has 0 tasks.

Ruled out:
- Out-of-memory, image pull failure or a bad model revision: no stopped tasks or error messages, and the rollout completed.
- Gateway crash or wrong port/path: the target is healthy and the health path returns 200.
- Model being slow: it has no tasks at all.

Could not check:
- Why the model was scaled to 0. CloudTrail does not return request parameters, so this may have been deliberate (for example to save cost in dev). Confirm with the owner before scaling it back to 1.
- Which IP address the health checker uses. It is probably not <operator-ip>, but I could not confirm that.
- Whether the /32 inbound rule was set on purpose at deploy time.
- What the ModifyLoadBalancerAttributes change at 19:45:17Z did (no parameters available).
- Model logs from before the scale-down: they are older than the 6-hour log window.

No suspicious instructions were found in the logs or alarm text.

# AI proposal

- Root cause: The model ECS service was scaled to desired count 0 by hand. A manual UpdateService call on llm-gateway-demo/model at 2026-12-11T19:56:02Z, made by the owner's IAM user outside the infra-pilot deploy, did this. deploy.yaml asks for 1 replica, so the service has 0 running tasks and the alarm fired. Separately, the gateway's load balancer only accepts inbound traffic from <operator-ip>/32, so the external checks time out.
- Runbook: ecs-scale-service service=model count=1
- Confidence: medium
- Expected effect: The model service's desired count goes from 0 to 1. One task from the unchanged llm-gateway-demo-model:6 starts, and RunningTaskCount returns to 1, which should clear llm-gateway-demo-model-no-running-tasks. The model check should show 1/1. The gateway URL checks will keep timing out until the ALB security group's inbound rule is fixed; no runbook covers that.
- Reasoning: The model has desired 0 and no crash signals, so this is not an OOM kill, a bad image or a hung process. Restart, memory and rollback runbooks don't apply. Revision 6 deployed healthy and only stopped after the manual UpdateService. ecs-scale-service with count 1 is the smallest fix, and it matches the 1 replica deploy.yaml asks for. llm-scale-gateway and llm-switch-to-hosted don't fit: the gateway is healthy and scaling the model restores local serving. Confidence is medium because the owner may have scaled the model down on purpose (dev cost); the approver should confirm with them first. Handoff for the gateway check failures: the infra-pilot-managed ALB security group sg-0815597b530e97c5f only allows tcp/80 from <operator-ip>/32. An engineer should widen the inbound rule in Terraform/deploy.yaml to include the health checker's and clients' source ranges. This is an infrastructure change, not a runbook. They should also check what the 19:45:17Z ModifyLoadBalancerAttributes call changed.

## Known facts (observed in the evidence)

- deploy.yaml asks for model replicas 1; the service now has desired 0
- The last deploy, run 20261211T192225Z, was recorded as deployed and healthy at 19:43:17Z, and the model:6 rollout completed
- A manual UpdateService on the model service at 19:56:02Z was followed 10 s later by a task stop and then steady state
- Gateway is 1/1 running, target 10.40.2.167:4000 is healthy, /health/liveliness returns 200, CPU about 2%, memory about 48%
- The ALB is internet-facing and active, but only <operator-ip>/32 may reach port 80; RequestCount is 0 and there are no ELB 5xx errors
- No suspicious instruction text was found in the alarm, logs or events

## Hypotheses (inferred, not shown directly)

- The 19:56:02Z UpdateService set desiredCount to 0. CloudTrail request parameters are not read, so this is inferred from desired 0 and the task stop that followed. The owner or the CloudTrail requestParameters would confirm it.
- The scale-down may have been deliberate, for example to save cost in dev. The owner should confirm before approving the scale-up.
- The health checker's source IP is not <operator-ip>, so the security group blocks it. The checker's egress IP would confirm this.
- The ModifyLoadBalancerAttributes call at 19:45:17Z is unrelated, but its parameters are unknown.

## Evidence references

- Alarm that started this triage
- Changes in the window before the alarm
- model / Service state and deployments
- model / Service events (newest first)
- gateway / Load balancer metrics for targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292
- Investigation

## Supporting evidence

- model: desired 0 · running 0 · pending 0; llm-gateway-demo-model:6 is PRIMARY, rollout COMPLETED, 0 failed tasks
- CloudTrail: ecs UpdateService on llm-gateway-demo, model at 2026-12-11T19:56:02Z, 8m before the alarm, by the owner's IAM user (not the infra-pilot deploy)
- Event at 01:26:12+05:30 (19:56:12Z): "has stopped 1 running tasks: (task 33573ce9...)", followed only by repeated "has reached a steady state"
- Alarm state reason: "[0.0 (11/12/26 19:56:00)] was less than the threshold (1.0)"
- No stopped-task reasons, no exit codes, no OOM or pull errors, no model logs or metrics
- ALB security group sg-0815597b530e97c5f inbound: only tcp/80 from <operator-ip>/32; gateway RequestCount is 0, the target is healthy and checks fail with "context deadline exceeded"
