# CloudWatch dashboard for a serving stack: load balancer traffic, latency and errors; ECS CPU,
# memory and running tasks; hosted Bedrock models (calls, latency, tokens, estimated cost); the
# self-hosted cost per request; benchmark results; alarm status. Built from metrics AWS already
# publishes, so it adds no agents, exporters or extra services.

data "aws_region" "current" {}

locals {
  region = coalesce(var.region, data.aws_region.current.region)

  lbs = {
    for svc, lb in var.load_balancers : svc => {
      lb = regex("(app/[^/]+/[^/]+)$", lb.alb_arn)[0]
      tg = regex("(targetgroup/[^/]+/[^/]+)$", lb.target_group_arn)[0]
    }
  }
  first_lb = length(local.lbs) > 0 ? values(local.lbs)[0] : null

  widget = { region = local.region, period = var.period, view = "timeSeries", stacked = false }

  lb_widgets = flatten([for svc, lb in local.lbs : [
    { type = "metric", width = 8, height = 6, properties = merge(local.widget, {
      title = "${svc}: requests and errors"
      stat  = "Sum"
      metrics = [
        ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", lb.lb, "TargetGroup", lb.tg, { label = "requests" }],
        [".", "HTTPCode_Target_5XX_Count", ".", ".", ".", ".", { label = "target 5XX" }],
        [".", "HTTPCode_Target_4XX_Count", ".", ".", ".", ".", { label = "target 4XX" }],
        [".", "HTTPCode_ELB_5XX_Count", "LoadBalancer", lb.lb, { label = "load balancer 5XX" }],
      ]
    }) },
    { type = "metric", width = 8, height = 6, properties = merge(local.widget, {
      title = "${svc}: response time (s)"
      metrics = [
        ["AWS/ApplicationELB", "TargetResponseTime", "LoadBalancer", lb.lb, "TargetGroup", lb.tg, { stat = "p50", label = "p50" }],
        ["...", { stat = "p95", label = "p95" }],
        ["...", { stat = "p99", label = "p99" }],
      ]
    }) },
    { type = "metric", width = 8, height = 6, properties = merge(local.widget, {
      title = "${svc}: healthy targets"
      stat  = "Minimum"
      metrics = [
        ["AWS/ApplicationELB", "HealthyHostCount", "TargetGroup", lb.tg, "LoadBalancer", lb.lb, { label = "healthy" }],
        [".", "UnHealthyHostCount", ".", ".", ".", ".", { label = "unhealthy", stat = "Maximum" }],
      ]
    }) },
  ]])

  ecs_widgets = [for w in [
    { type = "metric", width = 8, height = 6, properties = merge(local.widget, {
      title   = "ECS CPU utilisation (%)"
      stat    = "Average"
      metrics = [for s in var.services : ["AWS/ECS", "CPUUtilization", "ClusterName", var.cluster_name, "ServiceName", s, { label = s }]]
    }) },
    { type = "metric", width = 8, height = 6, properties = merge(local.widget, {
      title   = "ECS memory utilisation (%)"
      stat    = "Average"
      metrics = [for s in var.services : ["AWS/ECS", "MemoryUtilization", "ClusterName", var.cluster_name, "ServiceName", s, { label = s }]]
    }) },
    { type = "metric", width = 8, height = 6, properties = merge(local.widget, {
      title   = "ECS running tasks"
      stat    = "Maximum"
      metrics = [for s in var.services : ["ECS/ContainerInsights", "RunningTaskCount", "ClusterName", var.cluster_name, "ServiceName", s, { label = s }]]
    }) },
  ] : w if length(var.services) > 0]

  bedrock = { for i, k in sort(keys(var.bedrock_models)) : k => merge(var.bedrock_models[k], { i = i }) }
  bedrock_widgets = [for w in [
    { type = "metric", width = 8, height = 6, properties = merge(local.widget, {
      title   = "Bedrock invocations"
      stat    = "Sum"
      metrics = [for k, m in local.bedrock : ["AWS/Bedrock", "Invocations", "ModelId", m.model_id, { label = k }]]
    }) },
    { type = "metric", width = 8, height = 6, properties = merge(local.widget, {
      title   = "Bedrock latency p95 (ms)"
      metrics = [for k, m in local.bedrock : ["AWS/Bedrock", "InvocationLatency", "ModelId", m.model_id, { stat = "p95", label = k }]]
    }) },
    { type = "metric", width = 8, height = 6, properties = merge(local.widget, {
      title  = "Bedrock estimated cost per hour (USD, from token counts)"
      period = 3600
      # concat(list...) joins one level only; flatten() would also flatten each metric row into strings.
      metrics = concat(
        concat([], [for k, m in local.bedrock : [
          ["AWS/Bedrock", "InputTokenCount", "ModelId", m.model_id, { stat = "Sum", id = "in${m.i}", visible = false, period = 3600 }],
          ["AWS/Bedrock", "OutputTokenCount", "ModelId", m.model_id, { stat = "Sum", id = "out${m.i}", visible = false, period = 3600 }],
        ]]...),
        [for k, m in local.bedrock : [{
          expression = "(FILL(in${m.i},0) * ${m.input_usd_per_million} + FILL(out${m.i},0) * ${m.output_usd_per_million}) / 1000000"
          label      = "${k} USD"
          id         = "cost${m.i}"
        }]],
      )
    }) },
  ] : w if length(local.bedrock) > 0]

  cost_widgets = [for w in [
    { type = "metric", width = 12, height = 6, properties = merge(local.widget, {
      # Stack cost for the period (USD/h x period length) divided by the requests in that period, x 1,000.
      # PERIOD() keeps it right for any zoom level; periods with no requests are left empty, not infinite.
      title  = "Self-hosted cost per 1,000 gateway requests (USD; stack ${var.self_hosted_usd_per_hour} USD/h, all routes)"
      period = 300
      metrics = [
        ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", try(local.first_lb.lb, ""), "TargetGroup", try(local.first_lb.tg, ""), { stat = "Sum", id = "req", visible = false, period = 300 }],
        [{ expression = "IF(req > 0, ${var.self_hosted_usd_per_hour} * PERIOD(req) / 3600 / req * 1000)", label = "USD per 1,000 requests", id = "cpr" }],
      ]
    }) },
    { type = "text", width = 12, height = 6, properties = {
      markdown = join("\n", [
        "## Cost model",
        "Self-hosted: about **${var.self_hosted_usd_per_hour} USD per hour** whether or not it is busy, so the cost per request falls as traffic rises.",
        "Hosted (Bedrock): pay per token, so the cost per request is flat. The break-even point is where the two lines cross.",
      ])
    } },
  ] : w if var.self_hosted_usd_per_hour > 0 && local.first_lb != null]

  bench_widgets = length(var.bench_routes) == 0 ? [] : [
    for metric in ["P95Latency", "RequestsPerSecond"] : {
      type = "metric", width = 12, height = 6, properties = merge(local.widget, {
        title  = "Benchmark ${metric == "P95Latency" ? "p95 latency (ms)" : "requests per second"} by route and concurrency"
        view   = "bar"
        stat   = "Maximum"
        period = 86400
        metrics = concat([], [for r in var.bench_routes : [
          for c in var.bench_concurrency : ["InfraPilot/LLMBench", metric, "Route", r, "Concurrency", c, { label = "${r} x${c}" }]
        ]]...)
      })
    }
  ]

  alarm_widgets = concat(
    [for w in [
      { type = "alarm", width = 24, height = 3, properties = { title = "Key alarms: p95 latency and spend", alarms = var.key_alarm_arns } }
    ] : w if length(var.key_alarm_arns) > 0],
    [for w in [
      { type = "alarm", width = 24, height = 3, properties = { title = "Alarms", alarms = var.alarm_arns } }
    ] : w if length(var.alarm_arns) > 0],
  )

  widgets = concat(local.alarm_widgets, local.lb_widgets, local.ecs_widgets, local.bedrock_widgets, local.cost_widgets, local.bench_widgets)
}

resource "aws_cloudwatch_dashboard" "this" {
  dashboard_name = var.name
  dashboard_body = jsonencode({ widgets = local.widgets })
}
