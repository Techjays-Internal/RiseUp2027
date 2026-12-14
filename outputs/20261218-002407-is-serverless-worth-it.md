# Is serverless worth it?

**Short answer:** It depends on the workload. Serverless is usually worth it for low-traffic, bursty or event-driven work. It is often not worth it for steady, high-volume, latency-sensitive or long-running workloads.

**When it pays off**
- Idle time is free. Functions suit event handlers, glue code, and APIs with low or unpredictable traffic [1].
- One vendor example: 10M requests a month at 200 ms and 512 MB comes to about $19 on Lambda. A small always-on EKS setup costs about $103 [3]. Treat this as illustrative, because it assumes bursty traffic.
- You don't have to plan capacity, patch servers or run clusters. This lowers the operational skills your team needs [3].

**When it hurts**
- At steady traffic, a busy container has a lower per-request cost than Lambda's per-request plus duration pricing. API Gateway fees are easy to forget [1].
- Cold starts add latency, typically 100–500 ms for small functions and more for Java. Provisioned concurrency avoids them, but it is billed while configured, so cost moves toward container pricing [1][3].
- Each function instance handles one request, so a burst can open many database connections. Runs are capped at 15 minutes, and WebSockets and long streams fit poorly [1].
- Local development is harder, because emulators don't cover the surrounding queues and databases [1].
- Case study: Amazon Prime Video's video-quality monitoring was built on Lambda and Step Functions. It hit scaling limits and high cost, mainly from Step Functions state transitions and S3 reads and writes for intermediate data. Moving to a single process on ECS cut infrastructure cost by about 90% [2]. This was a data-heavy, high-throughput pipeline, so it isn't typical of all workloads.

**Middle ground:** Cloud Run, Fargate and Azure Container Apps run containers without server management. Cloud Run can also scale to zero. Many teams combine a container API with a few functions for events [1][3].

**Rule of thumb:** Start serverless if your traffic is small or spiky, or if you want to ship quickly. Price your actual traffic, and move hot, steady paths to containers when the bill or the limits start to hurt.

**Caveats:** Two of my sources are vendor or training blogs. Encore sells container tooling, and KodeKloud sells training. Their cost figures are simplified examples, not benchmarks. The Prime Video result comes from a single case, and the original post was debated at the time. The real crossover point depends on your duration, memory and traffic pattern.

## Sources

1. [Serverless vs Containers (2026): Cost, Cold Starts and Limits (Encore)](https://encore.dev/articles/serverless-vs-containers)
2. [Prime Video Switched from Serverless to EC2 and ECS to Save Costs (InfoQ)](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/)
3. [Serverless vs Containers in 2026 and When to Choose Each One (KodeKloud)](https://kodekloud.com/blog/serverless-vs-containers-in-modern-architectures-and-when-to-choose-each/)
