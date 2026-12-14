
### Step 1: aws_read (command=ecs describe-task-definition --task-definition llm-gateway-demo-model:8)
_The model is running task definition :9, registered 5 minutes before the alarm, with cpu 512. deploy.yaml asks for 2048. Since then the model's CPU has been near 97% and it generates about 1.4 tokens/s. I'll read revision :8 to confirm that :9 is the change that cut the CPU._

```
{
    "taskDefinition": {
        "taskDefinitionArn": "arn:aws:ecs:us-east-1:************:task-definition/llm-gateway-demo-model:8",
        "containerDefinitions": [
            {
                "name": "model",
                "image": "************.dkr.ecr.us-east-1.amazonaws.com/llm-gateway-demo/model:176d1619ce80",
                "cpu": 0,
                "portMappings": [
                    {
                        "containerPort": 8080,
                        "hostPort": 8080,
                        "protocol": "tcp",
                        "name": "main"
                    }
                ],
                "essential": true,
                "environment": [],
                "mountPoints": [],
                "volumesFrom": [],
                "secrets": [
                    {
                        "name": "LLAMA_API_KEY",
                        "valueFrom": "arn:aws:secretsmanager:[REDACTED]
                    }
                ],
                "privileged": false,
                "readonlyRootFilesystem": true,
                "logConfiguration": {
                    "logDriver": "awslogs",
                    "options": {
                        "awslogs-group": "/ecs/llm-gateway-demo/model",
                        "awslogs-region": "us-east-1",
                        "awslogs-stream-prefix": "model"
                    }
                },
                "systemControls": []
            }
        ],
        "family": "llm-gateway-demo-model",
        "taskRoleArn": "arn:aws:iam::************:role/llm-gateway-demo-model-task",
        "executionRoleArn": "arn:aws:iam::************:role/llm-gateway-demo-model-exec",
        "networkMode": "awsvpc",
        "revision": 8,
        "volumes": [],
        "status": "ACTIVE",
        "requiresAttributes": [
            {
                "name": "com.amazonaws.ecs.capability.logging-driver.awslogs"
            },
            {
                "name": "ecs.capability.execution-role-awslogs"
            },
            {
                "name": "com.amazonaws.ecs.capability.ecr-auth"
            },
            {
                "name": "com.amazonaws.ecs.capability.docker-remote-api.1.19"
            },
            {
                "name": "ecs.capability.secrets.asm.environment-variables"
            },
            {
                "name": "com.amazonaws.ecs.capability.docker-remote-api.1.17"
            },
            {
                "name": "com.amazonaws.ecs.capability.task-iam-role"
            },
            {
                "name": "ecs.capability.execution-role-ecr-pull"
            },
            {
                "name": "com.amazonaws.ecs.capability.docker-remote-api.1.18"
            },
            {
                "name": "ecs.capability.task-eni"
            }
        ],
        "placementConstraints": [],
        "compatibilities": [
            "EC2",
            "FARGATE",
            "MANAGED_INSTANCES"
        ],
        "runtimePlatform": {
            "cpuArchitecture": "ARM64",
            "operatingSystemFamily": "LINUX"
        },
        "requiresCompatibilities": [
            "FARGATE"
        ],
        "cpu": "2048",
        "memory": "4096",
        "registeredAt": "2026-12-14T10:15:23.172000+05:30",
        "registeredBy": "arn:aws:iam::************:user/<redacted-email>"
    },
    "tags": []
}
```

### Step 2: finish 
_Revision :8 has cpu 2048, matching deploy.yaml. Revision :9 has cpu 512 and went live 5 minutes before the alarm. Since then the model's CPU has been about 97% and it generates about 1.4 tokens/s. The evidence points to one cause, so I'm finishing._

**Findings** (finish): ROOT CAUSE: The model server is too slow because it doesn't have enough CPU. At 05:38:34Z a new task definition, llm-gateway-demo-model:9, was registered, and ECS rolled it out at 05:38:36Z, 5 minutes before the alarm. That revision cut the task CPU from 2048 (revision :8 and deploy.yaml) to 512, while memory stayed at 4096 MiB and the image stayed at 176d1619ce80. The model now has a quarter of the CPU it was given before. It runs at full CPU and generates about 1 token/s, so gateway requests take many seconds. This pushed the gateway's p95 TargetResponseTime above 3s, and some requests time out or fail.

EVIDENCE:
- Change timeline: CloudTrail shows RegisterTaskDefinition for llm-gateway-demo-model:9 at 05:38:34Z, then UpdateService for model with :9 at 05:38:36Z. The ECS deployment ecs-svc/1734388387928978978 finished (COMPLETED) at 05:43:22Z.
- Task definitions: :8 (aws_read) has cpu "2048", memory "4096", same image. :9 has cpu 512, memory 4096. deploy.yaml asks for model CPU 2048 and memory 4096. Revision :9 therefore differs from deploy.yaml and was not part of the infra-pilot deploy run 20261214T043856Z (04:44:55Z). It was a separate change; the actor is redacted.
- Model metrics: CPU max per 5 min was 7.0 → 0.4 → 97.1 → 97.3%. Memory was 27–31%, so it is not running out of memory. There were no stopped tasks or crashes, and 1/1 tasks are running.
- Model logs (llama.cpp): "eval time = 29810.24 ms / 44 tokens (693.26 ms per token, 1.44 tokens per second)". Prompt eval takes about 1000 ms per token, and one request took "total time = 30838.33 ms".
- Gateway and load balancer: TargetResponseTime p95 went from 0.008s to 11.274s and then 9.326s. The alarm's datapoints were 11.27, 9.40 and 9.35s. In the same 30 minutes there were 33 target 5XX responses and 5 load balancer 504s. Gateway logs show "Connection reset by peer" (48 lines) and "OpenAIException - Connection error". The 'finance-local' model group has no fallback, so those errors became HTTP 500s. Some resets probably happened while :9 was replacing the old task: task df04184… stopped at 05:41:03Z.
- Context: requests rose from about 2 per 5 min to 150 when the alarm fired, which made the slow model more visible. But the per-token latency is a capacity problem, not a load spike.

RULED OUT:
- Model down: running 1/1, health checks OK.
- Out of memory: memory around 31%, no exit 137.
- Bad image: same digest in :8 and :9, and the model is producing output.
- Gateway itself: CPU 22%, memory 49%, target healthy, health path returns 200, and there are no model_list or routing errors.
- Gateway task definition :7 dates from the approved deploy and is unchanged since.

ALSO NOTED (secondary, not the cause):
- The 'finance-local' model group has no fallbacks configured, so upstream failures go straight back to clients as 500s.
- The model service had several earlier UpdateService calls (05:09Z, 05:25Z) that restarted tasks on :8.
- An ELB ModifyLoadBalancerAttributes call at 04:47Z happened during the deploy; I didn't check what it changed.
- I found no suspicious instructions in the logs or the alarm text.

COULD NOT CHECK:
- Who made revision :9, or why (the actor is redacted).
- CloudWatch per-minute data after 05:45Z.
- Whether the earlier 05:09Z and 05:25Z model restarts had their own causes.

LIKELY FIX (for the runbook step): roll the model service back to llm-gateway-demo-model:8, or redeploy from deploy.yaml so CPU is 2048 again.
