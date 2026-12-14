# Is serverless worth it?

**Short answer:** It depends on the workload. Serverless is usually worth it for low, bursty or event-driven workloads and for small teams. It is often not worth it for steady, high-volume, latency-sensitive or long-running workloads.

**When it pays off**
- Idle time is free, so low or spiky traffic is cheap. KodeKloud's example is 10M Lambda invocations a month at about $19, against about $103 for an always-on Kubernetes setup [3]. That example compares against EKS, which is a pricey baseline, and the vendor-style figures are illustrative.
- It removes capacity planning and patching, and it needs a smaller ops skill set [3].
- It fits short, independent handlers for events from S3, SQS or EventBridge, plus glue code [1].

**When it doesn't**
- Steady traffic: a busy container's per-request cost is lower than Lambda's request-plus-duration pricing. The crossover depends on your own traffic, so price it yourself [1][3].
- Cold starts: these range from tens of milliseconds to a few seconds depending on runtime. Provisioned concurrency avoids them but moves the cost toward container pricing [1][3].
- Limits: Lambda has a 15-minute cap per invocation. Each environment handles one request, so bursts can open many database connections. Local development is also harder [1].
- Hidden per-request charges: API Gateway, Step Functions transitions and S3 operations add up. Prime Video's video-quality monitoring service, built on Lambda and Step Functions, cost too much at scale and hit account state-transition limits. It handled only about 5% of the expected load. Consolidating it into a single process on ECS/EC2 cut infrastructure costs by about 90% [2]. That was a data-heavy, high-throughput pipeline and is not typical of most apps.

**Middle ground:** Cloud Run, Fargate and Azure Container Apps give you serverless-style operations with container portability. Many teams use both models: a container API plus a few functions for events [1][3].

**Rule of thumb:** Start serverless for new, uncertain or spiky workloads and event glue. Move to containers when traffic is steady and high, latency targets are tight, or per-request costs climb.

**Caveats:** Encore, the source for [1], sells container tooling. KodeKloud [3] is an educational vendor. Neither is a neutral benchmark. The Prime Video account [2] is secondhand reporting of an Amazon engineer's post. I did not find independent, quantitative cost studies across many companies.

## Sources

1. [Serverless vs Containers (2026): Cost, Cold Starts and Limits (Encore)](https://encore.dev/articles/serverless-vs-containers)
2. [Prime Video Switched from Serverless to EC2 and ECS to Save Costs (InfoQ)](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/)
3. [Serverless vs Containers in 2026 (KodeKloud)](https://kodekloud.com/blog/serverless-vs-containers-in-modern-architectures-and-when-to-choose-each/)
