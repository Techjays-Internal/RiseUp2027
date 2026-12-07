# Is serverless worth it?

**Short answer:** It depends on the workload. Serverless is usually worth it for low, spiky or event-driven workloads. It is often not worth it for steady, high-volume, latency-sensitive or long-running ones.

**When it pays off**
- Idle time is free, so functions are cheapest for low or bursty traffic. They also scale out on a spike without configuration [1][3].
- It suits webhooks, scheduled jobs, and file or queue processing, where each run is short and started by an event [1][3].
- The provider handles host patching and capacity planning [3].

**When it tends not to**
- With steady traffic, a busy container's per-request cost is lower than Lambda's per-request plus duration price. Both sources say the break-even depends on request volume, duration and memory, so price your own traffic before committing [1][3].
- Cold starts hurt interactive APIs. Typical cold starts for small Node.js or Go functions are a few hundred milliseconds [1]. The fixes (Provisioned Concurrency, minimum instances) add a standing charge, so serverless starts to bill like a container [1][3].
- There are hard limits on run time and payload size.
  - Lambda caps invocations at 15 minutes [1]. Vercel's page gives 30 minutes for Lambda Event Functions and 15 minutes for Web Functions [3].
  - Payloads are capped at 6 MB (synchronous) and 1 MB (asynchronous). API Gateway cuts off at about 29–30 seconds [3].
- Each function environment handles one request at a time, so bursts can open many database connections [1]. Long-lived WebSockets and long streams fit containers better [1].
- Local testing and tracing are harder. Event triggers and IAM policies are hard to reproduce locally, so end-to-end tests often need a cloud stage [1][3].

**Real-world cautionary case:** Amazon Prime Video's video-quality monitoring tool was built on Step Functions, Lambda and S3. It supported only about 5% of the expected load. Costs were driven by S3 reads and writes of intermediate data and by Step Functions state transitions. Consolidating into a single process on ECS/EC2 cut infrastructure cost by over 90% [2]. This was a high-throughput, tightly coupled pipeline, so it is not evidence against serverless in general.

**Practical advice:** Many teams mix the two, using a container API for requests and functions for event handlers. Cloud Run sits in between, with containers that scale to zero [1].

**Caveats:** Sources [1] and [3] are vendors (Encore sells container tooling, Vercel sells serverless hosting). Their advice is consistent with each other and with the neutral reporting in [2]. I found no independent benchmarks giving exact crossover points, so treat the "steady traffic favors containers" rule as a heuristic.

## Sources

1. [Serverless vs Containers (2026): Cost, Cold Starts and Limits (Encore)](https://encore.dev/articles/serverless-vs-containers)
2. [Prime Video Switched from Serverless to EC2 and ECS to Save Costs (InfoQ)](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/)
3. [Serverless vs. containers for backend workloads (Vercel)](https://vercel.com/i/serverless-vs-containers)
