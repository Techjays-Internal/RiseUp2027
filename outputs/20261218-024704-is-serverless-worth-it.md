# Is serverless worth it?

**Short answer:** It depends mainly on traffic shape. Serverless is usually worth it for spiky, event-driven, or low-traffic workloads and for small teams that don't want to run infrastructure. It is often not worth it for steady, high-utilization services, long-running or GPU workloads, or workloads that need many database connections. Many mature teams use both.

**1. Cost depends on utilization.**
- Serverless bills per request and per GB-second, and idle time costs nothing. AWS's official pricing page says the free tier includes 1M requests and 400,000 GB-seconds per month [1]. A worked example from a vendor-affiliated blog puts 10M requests/month (200 ms, 512 MB) at roughly $19 on Lambda versus about $103 on a small EKS setup, but this is illustrative and the blog is not neutral [3].
- The advantage shrinks as utilization rises. Break-even estimates vary by source: one 2026 analysis says roughly 30–40% sustained utilization [4], another says a 40–50% duty cycle [5], and [4] also gives 5–10M invocations/day for typical request shapes. Treat these as rough rules of thumb and run your own numbers.
- Cost can flip the other way at scale. Prime Video's audio/video quality monitoring service moved from Step Functions + Lambda + S3 to a single process on ECS/EC2 and reported a 90% reduction in operational cost. The team cited high S3 read/writes and step-function state transitions, and said the distributed design wasn't adding much for its use case [6]. This is one well-documented example, not evidence that serverless is generally more expensive.
- Hidden costs exist on both sides. Observability tooling that charges per invocation can grow with traffic, and Kubernetes has fixed operational overhead [4].

**2. Performance: cold starts matter for some workloads, less for others.**
- Cold starts add latency when a new execution environment is created. Datadog's customer data (an older report, from around 2022) found Java cold starts about 2–3x longer than Python or Node.js, and that memory allocation affects cold-start duration [7].
- Mitigations include provisioned concurrency, SnapStart, and Graviton. Provisioned concurrency removes cold starts but adds a standing cost [5][4].
- Published cold-start numbers vary widely by source and runtime, so benchmark your own runtime before deciding [5][4].
- Other practical constraints: a 15-minute execution limit, coupled memory/CPU on many platforms, and connection storms when many concurrent functions open database connections (typically mitigated with a proxy) [5].

**3. Lock-in is a real but mostly switching-cost issue.**
- A 2026 empirical study of 306 IT professionals in India found 68.3% of serverless practitioners named provider-specific event-trigger formats as a major migration barrier, and that serverless had the most acute portability constraints among the cloud models studied [8]. It is a single-region survey, so generalize with care.
- Practitioner guidance is that lock-in is usually the cost of migrating (time, retraining, data movement), not an absolute inability to leave. Portable handlers, standard HTTP, and containers reduce exit costs [5].

**4. Where serverless fits well.** Cron/batch jobs, webhook receivers, event glue (queues, storage events), spiky APIs, and edge logic [4][5]. Serverless containers (Cloud Run, Fargate, Azure Container Apps) blur the line by allowing container images with scale-to-zero [4][2].

**5. Where containers usually win.** Steady high-throughput services, long-lived connection pools or in-memory state, and GPU or very large-memory workloads [4].

**Conflicting or uncertain evidence:** Most "2026" comparisons are vendor or consultancy blogs with differing numbers, and I did not independently verify their break-even figures. One blog's per-GB-second rate (about 1.6 cents per GB-second) is off by roughly 1000x from AWS's published rate ($0.0000166667 per GB-second, i.e. about 1.67 cents per 1,000 GB-s), so I relied on AWS's own pricing page for that number [1][4]. The Datadog data is from a few years ago. I could not access a 2026 peer-reviewed paper on serverless cost vs. traditional cloud (the publisher blocked automated reading), so it is not used here.

**Bottom line:** Serverless is worth it if your traffic is bursty or low, your team is small, and your workload fits the event/function model. Measure before committing: compare your steady-state cost and p99 latency against a container baseline, and consider a hybrid where serverless handles spiky edges and containers handle the steady core.

## Sources

1. [AWS Lambda Pricing (official)](https://aws.amazon.com/lambda/pricing/)
2. [The State of Serverless (Datadog)](https://www.datadoghq.com/state-of-serverless/)
3. [Serverless vs Containers in 2026 and When to Choose Each One (KodeKloud)](https://kodekloud.com/blog/serverless-vs-containers-in-modern-architectures-and-when-to-choose-each/)
4. [Serverless vs Containers in 2026: A Decision Framework (Wolyra)](https://wolyra.ai/serverless-vs-containers-2026-decision-framework/)
5. [Should You Use Serverless? Pros, Cons, and When It Makes Sense (Pitchwall)](https://pitchwall.co/blog/should-you-use-serverless-pros-cons-and-when-it-makes-sense)
6. [Prime Video Switched from Serverless to EC2 and ECS to Save Costs (InfoQ)](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/)
7. [The State of Serverless (Datadog) - cold starts by runtime](https://www.datadoghq.com/state-of-serverless/)
8. [Vendor Lock-In and Cloud Portability in Serverless Environments (JIER, 2026)](https://jier.org/index.php/journal/article/view/4500)
