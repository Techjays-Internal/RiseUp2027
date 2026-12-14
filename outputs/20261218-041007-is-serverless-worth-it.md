# Is serverless worth it?

**Short answer:** It depends on the workload. Serverless is usually worth it for low-traffic, bursty or event-driven work, and for small teams that want little operations work. It is often not worth it for steady, high-throughput or latency-critical services, or for chatty, tightly coupled pipelines.

**When it pays off**
- Idle time costs nothing, so functions win when traffic is low or spiky [1]. One worked example prices 10M invocations a month (200 ms, 512 MB) at about $19 on Lambda. A comparable always-on EKS setup comes to about $103 [3]. That comparison comes from a training vendor and is a simplified model.
- It removes capacity planning, server patching and scaling configuration [1][3].
- It suits event handlers and glue code (S3, SQS, EventBridge) and APIs with unpredictable traffic [1].

**When it doesn't**
- With steady traffic, a busy container has a lower per-request cost than Lambda's request plus duration pricing. Costs people forget include API Gateway per-request fees, and provisioned concurrency billed while idle [1][3].
- Cold starts range from tens of milliseconds to a few seconds, depending on runtime. Java without SnapStart is the worst case [3]. Latency-sensitive APIs may be better on containers [1][3].
- Limits include 15-minute executions and one request per environment. A burst of 500 concurrent requests can open 500 database pools. WebSockets and long-running work fit poorly. Local development is also harder [1].
- Prime Video's video-quality monitoring tool is a well-known case. It was built on Lambda and Step Functions and supported only about 5% of the expected load. Its costs came from S3 reads and writes and Step Functions state transitions. Consolidating it into a single process on ECS cut infrastructure costs by about 90% [2]. Note that this was one specific workload, not a verdict on serverless in general.

**Middle ground:** Cloud Run, Fargate and Azure Container Apps run containers with serverless-style operations. Cloud Run can scale to zero [1][3]. Many teams use both models together.

**Rule of thumb:** Price your own traffic (requests × duration × memory, against the container capacity needed at peak). Choose serverless if traffic is sporadic or events are short and independent. Choose containers if load is steady, latency targets are strict, or requests are long.

**Caveats:** Source [1] is from Encore, which sells container tooling. Source [3] is from KodeKloud, a training vendor. I found no neutral benchmark in this search, and the cost crossover point depends on your workload.

## Sources

1. [Serverless vs Containers (2026): Cost, Cold Starts and Limits – Encore](https://encore.dev/articles/serverless-vs-containers)
2. [Prime Video Switched from Serverless to EC2 and ECS to Save Costs – InfoQ](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/)
3. [Serverless vs Containers in 2026 and When to Choose Each One – KodeKloud](https://kodekloud.com/blog/serverless-vs-containers-in-modern-architectures-and-when-to-choose-each/)
