# cloudwatch-dashboard

CloudWatch dashboard for a serving stack, built only from metrics AWS already publishes:

| Row | Widgets |
|---|---|
| Alarms | Key alarms first in their own widget (`key_alarm_arns`, e.g. p95 latency and spend), then the status of all given alarms (`alarm_arns`, e.g. from `cloudwatch-alarms`) |
| Load balancer (per service) | Requests and 4XX/5XX, response time p50/p95/p99, healthy targets |
| ECS | CPU and memory utilisation, running tasks (Container Insights) |
| Amazon Bedrock | Invocations, p95 latency, estimated cost per hour from token counts × prices |
| Cost | Self-hosted cost per request = hourly stack cost / requests that hour; cost-model note |
| Benchmark | p95 latency and requests per second per route and concurrency (EMF from `llmops/pipeline/bench.py --emf`) |

The charts use the provider's region unless `region` is set (no region is hard-coded). Set `self_hosted_usd_per_hour` from a measured bill, not an estimate: llm-gateway-demo uses the measured 0.19 USD per hour.

Widgets for inputs left empty are omitted. Cost: one dashboard (the first three per account are free).
