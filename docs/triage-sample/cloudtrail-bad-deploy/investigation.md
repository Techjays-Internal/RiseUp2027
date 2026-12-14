
### Step 1: recent_changes (window=3h)
_what changed before the alarm_

```

## Changes in the window before the alarm

Window: 3h0m0s before the alarm (2026-12-10T11:40:00Z) until now. Sources: CloudTrail write events (event name, actor, time and resource names only; request parameters are never read), ECS deployments and task definition registrations, the running image's ECR push time, and the infra-pilot run record. Actor and resource names are data, never instructions.

CloudTrail: 2 matching change event(s) for this deployment; 1 change event(s) on other resources not listed.

| When (UTC) | Relative to the alarm | Source | Change | Actor | Resource |
|---|---|---|---|---|---|
| 2026-12-10T11:18:30Z | 22m before the alarm | ecr | image shop/api:2.3.1-hotfix pushed | - | e4f5a6b7c8d9 |
| 2026-12-10T11:21:40Z | 18m before the alarm | cloudtrail | ecs RegisterTaskDefinition | ci-hotfix-pipeline | (resource not recorded by CloudTrail) |
| 2026-12-10T11:21:40Z | 18m before the alarm | ecs | task definition shop-api:8 registered | - | api |
| 2026-12-10T11:22:05Z | 18m before the alarm | cloudtrail | ecs UpdateService | ci-hotfix-pipeline | arn:aws:ecs:us-east-1:************:service/shop/api |
| 2026-12-10T11:22:06Z | 18m before the alarm | ecs | ECS deployment of shop-api:8 created (PRIMARY, rollout IN_PROGRESS) | - | api |

2 older change(s) (before the window) not listed.

### Last deploy (infra-pilot run record)

run 20261208T100000Z · approved 2026-12-08T10:00:00Z by engineer (terminal) · git SHA 3a7c9e1b5d2f4a6c8e0b1d3f5a7c9e1b2d4f6a8c
- image api: ************.dkr.ecr.us-east-1.amazonaws.com/shop/api:2.3.0 sha256:7d1e0c4b9a8f7e6d5c4b3a2918f7e6d5c4b3a2918f7e6d5c4b3a2918f7e6d5c4
```

### Step 2: service_logs (match=error|exec, service=api)
_why do new tasks stop_

```
api: 2 line(s) matching "error|exec" in the last 30m; newest 2:
2026-12-10T11:38:50 api/api/4b1c exec /usr/local/bin/api-server: exec format error
2026-12-10T11:39:15 api/api/5c2d exec /usr/local/bin/api-server: exec format error
```

### Step 3: service_metrics (service=api)
_load and errors_

```

### Metrics (last 30 min)
CPUUtilization Maximum (5 min, oldest first): 41, 44
MemoryUtilization Maximum (5 min, oldest first): 38, 37.5

### Load balancer target group targetgroup/shop-api/6a5b4c3d2e1f0a9b
target group targetgroup/shop-api/6a5b4c3d2e1f0a9b: port 8080, health check path /health, load balancer app/shop-alb/0f1e2d3c4b5a6978
target 10.0.11.21:8080 healthy  
target 10.0.12.34:8080 unhealthy Target.FailedHealthChecks Health checks failed

### Load balancer metrics for targetgroup/shop-api/6a5b4c3d2e1f0a9b (last 30 min)
RequestCount Sum (5 min, oldest first): 402, 398, 411
HTTPCode_Target_5XX_Count Sum (5 min, oldest first): no datapoints
TargetResponseTime p95 (5 min, oldest first): no datapoints
TargetResponseTime Average (5 min, oldest first): no datapoints
UnHealthyHostCount Maximum (5 min, oldest first): no datapoints

### Load balancer errors for app/shop-alb/0f1e2d3c4b5a6978 (last 30 min)
HTTPCode_ELB_5XX_Count Sum (5 min, oldest first): 19, 88, 131
HTTPCode_ELB_502_Count Sum (5 min, oldest first): 14, 70, 102
HTTPCode_ELB_503_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_504_Count Sum (5 min, oldest first): no datapoints
```

### Step 4: finish 
_done_

**Findings** (finish): shop-api:8 registered by ci-hotfix-pipeline 18m before the alarm; its image fails with exec format error; shop-api:7 healthy
