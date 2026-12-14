# Is serverless worth it?

**Short answer:** It depends on the workload. Serverless is usually worth it for spiky, low-to-moderate, event-driven work and for small teams. It is often not worth it for steady, high-throughput, latency-critical, or chatty pipelines. This is based on two sources I read, and the second is a vendor-neutral training blog rather than primary data.

**When it tends to pay off**
- Sporadic or bursty traffic. One worked example puts 10M invocations/month at about $19 on Lambda, against about $103 for an always-on small Kubernetes setup. That is roughly 80% cheaper, but the figures come from a single illustrative blog calculation [2].
- Small teams. Serverless removes server provisioning, patching and scaling work, which lowers the skills your team needs [2].
- Scale-to-zero and fast per-request scaling [2].

**When it tends to hurt**
- Steady, predictable, high-utilization workloads. Containers are typically cheaper there, and the serverless cost advantage disappears as utilization rises [2].
- Latency-sensitive paths. Cold starts range from roughly 50–300 ms for lightweight runtimes to over 2 s at p99 for Java without SnapStart [2]. Provisioned concurrency removes them but adds idle-compute cost [2].
- Fine-grained, chatty workflows. Prime Video's video-quality monitoring tool was built on Lambda, Step Functions and S3. It hit cost and scaling limits: only about 5% of the expected load was supported, and it hit account limits on Step Functions state transitions. Costs came from heavy S3 reads/writes and state transitions. Consolidating into a single process on ECS/EC2 cut infrastructure cost by about 90% [1]. This was one specific workload, not a verdict on serverless in general.

**Middle ground:** Serverless containers (Cloud Run, Fargate, Azure Container Apps) give container portability with managed operations, so the choice is not strictly binary. Many architectures mix both [2].

**Rule of thumb:**
1. Start serverless for new, uncertain, or spiky workloads, because it is quick to build and cheap at low volume.
2. Re-evaluate when traffic becomes steady and the bill grows.
3. Avoid designs that make many tiny paid calls per unit of work.

**Caveats:** The cost numbers depend heavily on your own traffic, memory size, and region pricing. Model your own workload before deciding. I did not find independent large-scale studies.

## Sources

1. [Prime Video Switched from Serverless to EC2 and ECS to Save Costs (InfoQ)](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/)
2. [Serverless vs Containers in 2026 and When to Choose Each One (KodeKloud)](https://kodekloud.com/blog/serverless-vs-containers-in-modern-architectures-and-when-to-choose-each/)
