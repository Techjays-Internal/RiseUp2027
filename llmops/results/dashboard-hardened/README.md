# Dashboard panels — hardened live run (8 Dec 2026, 5:55–6:35 PM IST)

Exported from the CloudWatch dashboard `llm-gateway-demo` (module `modules/aws/cloudwatch-dashboard`) with
`GetMetricWidgetImage`; times on the x-axis are UTC. File numbers are the widget positions on the dashboard.

| Panel | Shows |
|---|---|
| 01–03 | Load balancer: requests and 4XX/5XX, response time p50/p95/p99, healthy targets |
| 04–06 | ECS: CPU, memory, running tasks (gateway and model) |
| 07–09 | Bedrock: invocations, p95 latency, estimated cost per hour from token counts |
| 10 | Self-hosted cost per 1,000 gateway requests (stack cost ÷ requests per 5-minute period); re-rendered with the corrected formula from the stored metrics |
| 11 | **Text widget** (the cost model explained below), so CloudWatch cannot export it as an image; its content is [11-cost-model.md](11-cost-model.md) |
| 12–13 | Benchmark p95 latency and requests per second per route and concurrency (published by `bench.py --put-metrics`) |

The first, unhardened run's panels are in `../run1-unhardened/dashboard/` (kept for comparison; its panel 10 used the earlier,
incorrect cost formula and was removed).
