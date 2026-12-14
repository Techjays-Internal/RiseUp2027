# Is serverless worth it?

**Short answer:** It depends on your workload. Serverless is usually worth it for spiky, low-volume or event-driven work, and for small teams that want little operations work. It is often not worth it for steady, heavy, long-running or latency-sensitive workloads. Many teams end up with a hybrid.

**When it pays off**
- Billing is per request and execution time, and an idle service can scale to zero. Bursty, short-lived work is cheapest on serverless [1].
- The provider handles host patching and capacity planning [1].
- Cloudflare, which sells serverless, says it suits apps with inconsistent traffic and fast iteration, and it recommends hybrids [3].
- Good fits: webhooks, spiky APIs, scheduled jobs, and file or event processing [1].

**When it doesn't**
- Cold starts hurt interactive APIs. The fixes (Provisioned Concurrency, minimum instances) add standing charges, so serverless starts to bill like containers [1].
- Limits: Lambda event functions cap at 30 minutes and about 10 GB of memory. Payloads are capped at 6 MB (synchronous) and 1 MB (asynchronous). API Gateway times out at about 29–30 seconds. You also pay for time spent waiting [1].
- Local testing and tracing are harder because triggers, IAM and gateways are hard to reproduce locally [1][3].
- Steady, high-throughput load is cheaper on containers, especially with savings plans or spot capacity [1].
- Cautionary example: Amazon Prime Video's video-quality monitoring tool was built on Lambda and Step Functions. It handled only about 5% of the expected load and was costly, because of heavy S3 traffic and Step Functions state transitions. Moving it into a single process on ECS/EC2 cut costs by over 90% [2]. This was one specific, data-heavy pipeline, not a verdict on serverless in general.

**Practical advice:** Price out real traffic on both models before committing. Vercel suggests a full week of traffic [1]. Start with serverless for new, uncertain or bursty workloads. Move a service to containers if it becomes steady and heavy, or if it hits the limits above.

**Caveats:** Vercel and Cloudflare both sell serverless platforms, and Cloudflare's claim that serverless is "usually more cost-effective" [3] is more optimistic than the neutral-looking cost analysis. I did not find an independent benchmark. The Prime Video case is a single anecdote.

## Sources

1. [Serverless vs. containers for backend workloads - Vercel](https://vercel.com/i/serverless-vs-containers)
2. [Prime Video Switched from Serverless to EC2 and ECS to Save Costs - InfoQ](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/)
3. [Serverless Computing vs. Containers - Cloudflare](https://www.cloudflare.com/learning/serverless/serverless-vs-containers/)
