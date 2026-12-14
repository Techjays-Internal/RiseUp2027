# Dashboard `llm-gateway-demo`: live export

Exported 2026-12-11T06:40:57Z (UTC) with `llmops/pipeline/export_dashboard.py`: every metric panel rendered by CloudWatch (GetMetricWidgetImage) from the live dashboard definition ([dashboard-definition.json](dashboard-definition.json)), last 1 h, nothing re-drawn locally. Text panels are saved as markdown.

**Reading the panels.** Panel numbers are the widget positions on the dashboard. Widget 01 is the
alarm-status widget, which CloudWatch cannot render as an image (its 11 alarms are listed in
[dashboard-definition.json](dashboard-definition.json)). Widget 12 is the text widget (cost model), saved as
markdown. Panel 11, self-hosted cost per 1,000 gateway requests, reads about $0.11–0.17 here because this
run sent light traffic (a 4-minute load test inside the hour): the stack's fixed $0.19/hour is divided
by few requests. At the measured full-load throughput the same formula gives $0.019 (`llmops/results/cost.md`,
which also shows the modelled 10% load figure, $0.187). Same formula, different load.

| Panel | Title | File |
|---|---|---|
| 02 | gateway: requests and errors | [02-gateway-requests-and-errors.png](02-gateway-requests-and-errors.png) |
| 03 | gateway: response time (s) | [03-gateway-response-time-s.png](03-gateway-response-time-s.png) |
| 04 | gateway: healthy targets | [04-gateway-healthy-targets.png](04-gateway-healthy-targets.png) |
| 05 | ECS CPU utilisation (%) | [05-ecs-cpu-utilisation.png](05-ecs-cpu-utilisation.png) |
| 06 | ECS memory utilisation (%) | [06-ecs-memory-utilisation.png](06-ecs-memory-utilisation.png) |
| 07 | ECS running tasks | [07-ecs-running-tasks.png](07-ecs-running-tasks.png) |
| 08 | Bedrock invocations | [08-bedrock-invocations.png](08-bedrock-invocations.png) |
| 09 | Bedrock latency p95 (ms) | [09-bedrock-latency-p95-ms.png](09-bedrock-latency-p95-ms.png) |
| 10 | Bedrock estimated cost per hour (USD, from token counts) | [10-bedrock-estimated-cost-per-hour-usd-from-token-counts.png](10-bedrock-estimated-cost-per-hour-usd-from-token-counts.png) |
| 11 | Self-hosted cost per 1,000 gateway requests (USD; stack 0.19 USD/h, all routes) | [11-self-hosted-cost-per-1-000-gateway-requests-usd-stack-0-19-u.png](11-self-hosted-cost-per-1-000-gateway-requests-usd-stack-0-19-u.png) |
| 12 | text (markdown saved verbatim) | [12-text.md](12-text.md) |
| 13 | Benchmark p95 latency (ms) by route and concurrency | [13-benchmark-p95-latency-ms-by-route-and-concurrency.png](13-benchmark-p95-latency-ms-by-route-and-concurrency.png) |
| 14 | Benchmark requests per second by route and concurrency | [14-benchmark-requests-per-second-by-route-and-concurrency.png](14-benchmark-requests-per-second-by-route-and-concurrency.png) |
