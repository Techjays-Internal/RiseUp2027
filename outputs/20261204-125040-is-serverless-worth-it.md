# Is serverless worth it?

**Short answer:** It depends on the workload. Serverless is usually worth it for low, bursty or event-driven workloads. It is often not worth it for steady, high-volume, latency-sensitive or long-running work. Many teams use both. This is based on a small set of sources.

**When it tends to pay off**
- Idle time is free. A function that gets ten requests a day costs almost nothing, and spikes scale out without configuration [1].
- It suits event handlers, glue code and APIs with low or unpredictable traffic [1].
- It reduces the operational skills your team needs [3].
- KodeKloud's worked example: 10M invocations a month at 200ms and 512MB costs about $19 on Lambda. A comparable always-on EKS setup costs about $103. KodeKloud calls that roughly 80% cheaper for bursty traffic [3]. Treat this as illustrative, since it depends on the assumptions.

**When it tends not to**
- With steady traffic, a busy container's per-request cost is lower than Lambda's per-request plus duration price. The crossover depends on request duration, memory and how evenly traffic is spread, so price your own workload [1][3].
- Hidden costs include API Gateway per-request charges [1].
- Technical limits:
  - Lambda has a 15-minute cap per invocation.
  - Bursts can open many database connection pools.
  - Cold starts add latency, ranging from tens of ms to a few seconds depending on runtime. Provisioned concurrency removes them but adds idle-compute cost.
  - WebSockets and long streams fit containers better.
  - Local development is harder [1][3].
- Real-world case: Amazon Prime Video's video-quality monitoring tool was built on Lambda and Step Functions. It hit scaling limits at about 5% of the expected load and was expensive, because of heavy S3 traffic and many Step Functions state transitions. Consolidating it into one process on ECS/EC2 cut cost by about 90% [2]. This was one specific, data-heavy workload, not a verdict on serverless generally.

**Middle ground:** Cloud Run, Fargate and Azure Container Apps blur the line between serverless and containers. Cloud Run, for example, can scale to zero [1][3].

**Caveats:** Sources [1] (Encore) and [3] (KodeKloud) are vendor or training-company blogs, and [1] sells container tooling. I found no neutral benchmark with hard numbers, so the exact crossover point for your workload is not established here.

## Sources

1. [Serverless vs Containers (2026): Cost, Cold Starts and Limits](https://encore.dev/articles/serverless-vs-containers)
2. [Prime Video Switched from Serverless to EC2 and ECS to Save Costs (InfoQ)](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/)
3. [Serverless vs Containers in 2026 and When to Choose Each One (KodeKloud)](https://kodekloud.com/blog/serverless-vs-containers-in-modern-architectures-and-when-to-choose-each/)
