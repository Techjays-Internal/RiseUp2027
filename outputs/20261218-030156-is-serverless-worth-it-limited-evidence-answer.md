# Is serverless worth it? (limited-evidence answer)

**Summary:** I couldn't verify this with sources. Every page fetch failed with a network error, so I read none of the pages I found. I'm not citing any, and what follows is not independently confirmed. The honest short answer is that it depends on the workload.

**What the search results suggest (snippets only, unverified):**
- Recent comparison articles (KodeKloud, Encore, Techplained and others) frame serverless vs containers as a trade-off. The factors they list are cost at different traffic levels, cold starts, execution limits, database connections, local development and lock-in. Some mention a "crossover point" where containers become cheaper at steady, high traffic.
- A widely reported 2023 Amazon Prime Video case study described moving one video-monitoring pipeline from serverless and microservices to a single-process service on EC2/ECS. It reported more than 90% lower infrastructure cost. Per the snippets, the cost came largely from orchestration and data transfer between components. It was one specific, high-throughput workload, so it doesn't show that serverless is bad in general.

**General rule of thumb (my own background knowledge, not verified here):**
- Serverless tends to be worth it for spiky, unpredictable or low-volume traffic, event-driven glue, and small teams that want little operational work.
- Containers or VMs tend to be better for steady, high-throughput workloads, long-running jobs, latency-sensitive services and cases where portability matters.

**Uncertainty:** I have no verified benchmarks or cost figures. Before deciding, estimate your own request volume and cost per million requests. Compare that with an always-on container, and include the engineering time each option would take.

## Sources

_No reliable sources were found._
