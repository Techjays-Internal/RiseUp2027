# aws-llm-dashboard

Cost and latency dashboard for a model gateway, as code, plus three alarms. It reads the
metrics `llmops/gateway` publishes to CloudWatch once a minute (`CLOUDWATCH_NAMESPACE`; raw
latency values, so p50 and p95 are exact). The host role needs `cloudwatch:PutMetricData`,
which `aws-compose-host`'s CloudWatch agent policy already grants.

Graphs: latency p50 and p95 per model, requests, 5xx errors, tokens, hosted spend per hour,
serving host CPU. Alarms: p95 latency, hosted spend per hour, error rate.

```hcl
module "dashboard" {
  source          = "../../../modules/aws-llm-dashboard"
  name            = "bos-staging-model"
  region          = "us-east-1"
  environment     = "staging-model"
  models          = ["bos-finsent-base", "bos-finsent-ft", "gemini-3.8-flash"]
  instance_id     = module.host.instance_id
  p95_latency_ms  = 5000
  alarm_topic_arn = module.alarms.topic_arn
}
```

Metrics it expects (namespace `BOS/ModelGateway`, dimensions `[Environment, Model]` and
`[Environment]`): `Latency` (ms), `Requests`, `Errors`, `PromptTokens`, `CompletionTokens`,
`CostUSD`. Self-hosted models report `CostUSD = 0`: their cost is the instance hour.
