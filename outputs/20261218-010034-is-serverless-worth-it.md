# Is serverless worth it?

**Short answer:** It depends on the workload. Serverless is usually worth it for bursty, event-driven, low-to-moderate-traffic work, and for small teams that want less ops work. It is often not worth it for steady, high-throughput, long-running or latency-critical services.

**Where it pays off**
- Short, bursty jobs cost least on serverless. Examples are webhooks, spiky APIs, scheduled jobs and file or event processing. With scale-to-zero you pay nothing while idle [1].
- One worked example is 10M Lambda invocations a month (200 ms, 512 MB). It comes to about $19/month, against about $103/month for a small always-on Kubernetes setup. That is the vendor-neutral-ish training site's illustration, not a universal figure [3].
- The provider handles patching and capacity, which lowers the skills your team needs [1][3].

**Where it hurts**
- **Steady load:** Containers cost less per request once utilization is high. The crossover depends on request volume, duration and memory, so price a real week of traffic on both before you commit [1][3].
- **Cold starts:** These matter for interactive, latency-sensitive APIs. The fixes, such as provisioned concurrency or minimum instances, add a standing charge. That makes serverless bill more like containers [1][3].
- **Limits:** Lambda event functions are capped at 30 minutes per invocation. Synchronous payloads are capped at 6 MB. API Gateway times out at about 29–30 seconds. Local disk and state don't persist between runs [1].
- **Testing and tracing:** Event triggers and IAM are hard to reproduce locally, and requests are harder to trace across services [1].
- **Cost surprises in chatty designs:** Prime Video's video-quality tool used Lambda, Step Functions and S3. It hit about 5% of its expected load, and costs were driven by many state transitions and S3 reads and writes. Consolidating into one process on ECS/EC2 cut infrastructure cost by about 90% [2]. This was one specific workload, a continuous per-second stream analysis. It isn't proof that serverless is bad in general.

**Middle ground:** Serverless containers (Cloud Run, Fargate, Azure Container Apps) give you scale-to-zero or managed hosts with fewer function limits. Most real systems mix models [3].

**Rule of thumb:** Start with serverless for spiky or event-driven work, or when team time is scarce. Move a service to containers if it runs hot all day, needs long runs or consistently low latency, or if its bill is dominated by per-invocation or orchestration charges.

**Caveats:** Sources are mostly vendor or training blogs (Vercel, KodeKloud). Vercel sells serverless hosting. The Prime Video case comes from a 2023 report, and InfoQ's coverage is secondhand. I didn't find a large independent benchmark.

## Sources

1. [Serverless vs. containers for backend workloads - Vercel](https://vercel.com/i/serverless-vs-containers)
2. [Prime Video Switched from Serverless to EC2 and ECS to Save Costs - InfoQ](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/)
3. [Serverless vs Containers in 2026 - KodeKloud](https://kodekloud.com/blog/serverless-vs-containers-in-modern-architectures-and-when-to-choose-each/)
