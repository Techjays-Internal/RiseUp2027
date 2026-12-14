# Is serverless worth it?

**Short answer:** It depends on your workload. Serverless is usually worth it for spiky, event-driven or early-stage work. It is often not worth it as the default for a whole system, especially steady high-traffic, latency-critical or long-running workloads.

**Where it pays off**
- **Idle or bursty workloads.** You pay per request and per compute-second, not for idle servers. Examples are cron jobs, webhooks, and file-upload processing. Dev and test environments also fit [1][2][3].
- **Scaling without setup.** Functions fan out automatically, within platform quotas [1][2].
- **Small teams.** There are no servers to patch, and you reach launch sooner when you have no platform team [1][3].
- **Adoption pattern.** The CNCF 2024 survey, as cited by Redwerk, found 44% of organisations use serverless for a few applications. Only 11% use it for most or all, and 23% plan not to use it [3]. That fits "serverless at the edges" better than "serverless everywhere".

**Where it hurts**
- **Steady traffic costs more.** One source says independent break-even analyses put the crossover with containers at roughly 40–50% duty cycle [1]. This is a secondary claim, and I didn't check the underlying analyses. The key question is whether your workload is mostly idle or constantly busy [2].
- **Cold starts and tail latency.** They range from tens of milliseconds to seconds. Mitigations such as provisioned concurrency add a standing charge [1][2]. Since 1 Aug 2025, AWS also bills for the init phase [3].
- **Database connection storms.** Hundreds of concurrent functions can exhaust DB connections unless you use a proxy [1].
- **Limits.** Lambda has a 15-minute cap, and memory and CPU are coupled. Runaway retries can also cause cost spikes [1][2].
- **Harder debugging.** Tracing across many functions is more work than reading one monolith's logs [1][3].
- **Lock-in.** Leaving means rebuilding the integration, data and auth layers. The main cost is switching effort rather than being unable to leave [1][3].
- **Audit and compliance.** Complete, immutable audit trails are harder to guarantee [3].

**Practical rule:** Use serverless for event-shaped, latency-tolerant or unpredictable work, and for early products. Use containers or reserved capacity for steady, high-volume, latency-sensitive or long-running core services. Serverless containers such as Cloud Run or Fargate, or Lambda on provisioned capacity, are middle options [1]. Estimate cost from your own duty cycle before committing.

**Caveats:** All three sources are blogs, some from vendors or consultancies that sell cloud services, and none is a neutral benchmark. The 40–50% break-even figure varies with memory, region and pricing. I couldn't retrieve case studies, such as reported cost reversals from serverless back to monoliths, because of a search failure.

## Sources

1. [Should You Use Serverless? Pros, Cons, and When It Makes Sense (Pitchwall)](https://pitchwall.co/blog/should-you-use-serverless-pros-cons-and-when-it-makes-sense)
2. [Serverless Architecture: When to Use It (and When Not To) (Syncfusion)](https://www.syncfusion.com/blogs/post/serverless-architecture)
3. [Serverless Architecture: Pros, Cons, and When to Use It (Redwerk)](https://redwerk.com/blog/serverless-architecture/)
