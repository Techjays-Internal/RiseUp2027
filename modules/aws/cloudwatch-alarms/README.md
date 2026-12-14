# CloudWatch alarms (`aws/cloudwatch-alarms`)

CloudWatch alarms for a deployed app: per public load balancer, target 5XX count, p95 response time and healthy hosts; per ECS service, running tasks below desired and CPU and memory utilisation. `infra-pilot watch <app>` polls these alarms and starts triage when one enters ALARM.

## Usage

```hcl
module "alarms" {
  source       = "../../modules/aws/cloudwatch-alarms"
  name         = "shop"
  cluster_name = module.ecs_cluster.name
  services     = ["web", "api"]
  load_balancers = {
    web = { alb_arn = module.alb.arn, target_group_arn = module.alb.target_group_arn }
  }
  # dev: lenient thresholds, so short spikes do not start a triage
  target_5xx_threshold        = 20
  response_time_p95_threshold = 3
  evaluation_periods          = 5
  tags                        = local.tags
}
```

## Alarms

| Key (`alarm_names`) | Metric | Fires when |
|---|---|---|
| `<service>-target-5xx` | `AWS/ApplicationELB HTTPCode_Target_5XX_Count` (Sum) | more than `target_5xx_threshold` per period; no data = not breaching |
| `<service>-response-time-p95` | `AWS/ApplicationELB TargetResponseTime` (p95) | above `response_time_p95_threshold` seconds |
| `<service>-healthy-hosts` | `AWS/ApplicationELB HealthyHostCount` (Minimum) | below 1 (a service scaled to zero raises no target 5XX); no data = breaching |
| `<service>-running-tasks` | `ECS/ContainerInsights DesiredTaskCount - RunningTaskCount` (metric math) | above 0 |
| `<service>-cpu` / `<service>-memory` | `AWS/ECS CPUUtilization` / `MemoryUtilization` (Average) | above `cpu_threshold` / `memory_threshold` percent (null = no alarm) |
| `<service>-bedrock-spend` (only with `bedrock_spend`) | `AWS/Bedrock InputTokenCount` / `OutputTokenCount` per model × price per million tokens (metric math, USD per hour) | above `bedrock_spend.usd_per_hour_threshold`; no data = not breaching |

Every alarm changes state after `evaluation_periods` periods of `period` seconds (or `datapoints_to_alarm` of them). Alarm names are `<name>-<key>`; every alarm is tagged `app = <name>` (unless `tags` sets `app`) and `service = <service>`, which is how `infra-pilot watch` finds the alarms of one deployment and the service each belongs to. With `sns_topic_arn`, the topic is notified on ALARM and on OK.

## Notes

- Running-task alarms need Container Insights on the cluster; the `ecs-cluster` module enables it.
- `alb_arn` and `target_group_arn` accept a full ARN or its ARN suffix; the module derives the suffix CloudWatch uses as the dimension value.
- Alarms cost about $0.10 per standard metric per month (the metric-math alarms count each metric: running tasks two, Bedrock spend two per model; the p95 alarm one).
- The module reads no data and creates nothing but alarms; it needs only `cloudwatch:PutMetricAlarm`, `DeleteAlarms`, `TagResource` and `Describe*` to apply.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Deployment name (the app, e.g. "shop" or "shop-staging"). Every alarm is named "<name>-<service>-<check>" and tagged app = <name>; `infra-pilot watch <name>` finds the alarms by both. |
| `cluster_name` | `string` | `null` | ECS cluster of the services (module ecs-cluster output name). Required when services is not empty. |
| `services` | `list(string)` | `[]` | ECS service names to watch (the ecs-service module's name input, one per spec service). Each gets a running-tasks alarm and, when their thresholds are set, CPU and memory alarms. |
| `load_balancers` | `map(object({` | `{}` | Public load balancers to watch: service name => { alb_arn, target_group_arn }. Either value may be the full ARN (module alb-load-balancer outputs arn and target_group_arn) or its ARN suffix (app/<name>/<id>, targetgroup/<name>/<id>). Each gets target 5XX, p95 response time and healthy-host alarms. |
| `target_5xx_threshold` | `number` | `5` | Alarm when the targets return more than this many HTTP 5XX responses in one period (HTTPCode_Target_5XX_Count, Sum). |
| `response_time_p95_threshold` | `number` | `1.5` | Alarm when the p95 target response time (TargetResponseTime, seconds) is above this value. |
| `healthy_hosts_alarm` | `bool` | `true` | Alarm when a load-balanced service has no healthy target (HealthyHostCount < 1): catches a service scaled to zero, which raises no target 5XX. |
| `running_tasks_alarm` | `bool` | `true` | Alarm when a service runs fewer tasks than desired (Container Insights RunningTaskCount < DesiredTaskCount; the ecs-cluster module enables Container Insights). |
| `cpu_threshold` | `number` | `85` | Alarm when a service's average CPU utilisation (AWS/ECS CPUUtilization, percent) is above this value; null = no CPU alarm. |
| `memory_threshold` | `number` | `85` | Alarm when a service's average memory utilisation (AWS/ECS MemoryUtilization, percent) is above this value; null = no memory alarm. |
| `period` | `number` | `60` | Length of one evaluation period in seconds (60 or a multiple of 60). |
| `evaluation_periods` | `number` | `3` | Number of periods evaluated before an alarm changes state. |
| `datapoints_to_alarm` | `number` | `null` | Breaching periods (out of evaluation_periods) that raise the alarm; null = all of them. |
| `sns_topic_arn` | `string` | `null` | SNS topic notified when an alarm enters ALARM and when it returns to OK (module sns-topic output topic_arn); null = no notification (infra-pilot watch polls the alarm state). |
| `bedrock_spend` | `object({service, usd_per_hour_threshold, period = 300, models = map({model_id, input_usd_per_million, output_usd_per_million})})` | `null` | Spend alarm on the estimated Bedrock cost (token counts × list price, USD per hour); same formula as the cloudwatch-dashboard cost panel. At most 5 models. |
| `tags` | `map(string)` | `{}` | Tags applied to every alarm. The module adds app = name (unless tags sets app) and service = <service> on each alarm. |

## Outputs

| Name | Description |
|---|---|
| `alarm_names` | Alarm names: "<service>-<check>" => alarm name (checks: target-5xx, response-time-p95, healthy-hosts, cpu, memory, running-tasks). |
| `alarm_arns` | Alarm ARNs: "<service>-<check>" => ARN (for composite alarms or dashboards). |
| `alarm_name_prefix` | Prefix of every alarm name ("<name>-"); infra-pilot watch lists the alarms with it. |

## Tests

`terraform test` in this directory runs offline plan tests with a mock provider (no emulator or credentials): alarm set and naming, thresholds, ARN-suffix dimensions, tags, SNS actions, disabling alarms, and input validation.
