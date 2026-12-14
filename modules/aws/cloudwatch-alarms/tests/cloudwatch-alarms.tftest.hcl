# Offline plan tests (mock provider: no emulator or credentials needed).
mock_provider "aws" {}

variables {
  name         = "shop"
  cluster_name = "shop"
  services     = ["web", "api"]
  load_balancers = {
    web = {
      alb_arn          = "arn:aws:elasticloadbalancing:us-east-1:000000000000:loadbalancer/app/shop-web/fedcba9876543210"
      target_group_arn = "targetgroup/shop-web-tg/0123456789abcdef"
    }
  }
  tags = { app = "shop", environment = "dev", managed-by = "infra-pilot" }
}

run "defaults_cover_alb_and_services" {
  command = plan
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.metric) == 7 && length(aws_cloudwatch_metric_alarm.running_tasks) == 2
    error_message = "want 3 ALB alarms (5xx, p95, healthy hosts) + 2 x (cpu, memory) + 2 running-tasks alarms"
  }
  assert {
    condition = (
      aws_cloudwatch_metric_alarm.metric["web-target-5xx"].alarm_name == "shop-web-target-5xx" &&
      aws_cloudwatch_metric_alarm.metric["web-target-5xx"].metric_name == "HTTPCode_Target_5XX_Count" &&
      aws_cloudwatch_metric_alarm.metric["web-target-5xx"].threshold == 5 &&
      aws_cloudwatch_metric_alarm.metric["web-target-5xx"].dimensions["LoadBalancer"] == "app/shop-web/fedcba9876543210" &&
      aws_cloudwatch_metric_alarm.metric["web-target-5xx"].dimensions["TargetGroup"] == "targetgroup/shop-web-tg/0123456789abcdef"
    )
    error_message = "5XX alarm: name, metric, threshold or ARN-suffix dimensions wrong"
  }
  assert {
    condition = (
      aws_cloudwatch_metric_alarm.metric["web-response-time-p95"].extended_statistic == "p95" &&
      aws_cloudwatch_metric_alarm.metric["web-response-time-p95"].statistic == null &&
      aws_cloudwatch_metric_alarm.metric["web-response-time-p95"].threshold == 1.5
    )
    error_message = "latency alarm must use p95 with the default 1.5 s threshold"
  }
  assert {
    condition = (
      aws_cloudwatch_metric_alarm.metric["api-cpu"].dimensions["ServiceName"] == "api" &&
      aws_cloudwatch_metric_alarm.metric["api-cpu"].dimensions["ClusterName"] == "shop" &&
      aws_cloudwatch_metric_alarm.metric["api-memory"].threshold == 85
    )
    error_message = "ECS utilisation alarms must target the service in the cluster"
  }
  assert {
    condition = (
      aws_cloudwatch_metric_alarm.running_tasks["api"].alarm_name == "shop-api-running-tasks" &&
      aws_cloudwatch_metric_alarm.running_tasks["api"].comparison_operator == "GreaterThanThreshold" &&
      aws_cloudwatch_metric_alarm.running_tasks["api"].threshold == 0
    )
    error_message = "running-tasks alarm must fire on desired - running > 0"
  }
  assert {
    condition = alltrue([for a in values(aws_cloudwatch_metric_alarm.metric) :
    a.tags["app"] == "shop" && a.tags["environment"] == "dev" && contains(["web", "api"], a.tags["service"])])
    error_message = "every alarm carries the app, environment and service tags (infra-pilot watch reads them)"
  }
  assert {
    condition     = alltrue([for a in values(aws_cloudwatch_metric_alarm.metric) : length(a.alarm_actions) == 0])
    error_message = "no SNS topic: no alarm actions"
  }
  assert {
    condition     = length(output.alarm_names) == 11 && output.alarm_names["web-running-tasks"] == "shop-web-running-tasks" && output.alarm_names["web-no-running-tasks"] == "shop-web-no-running-tasks" && output.alarm_name_prefix == "shop-"
    error_message = "alarm_names output wrong"
  }
}

run "lenient_dev_thresholds_and_sns" {
  command = plan
  variables {
    target_5xx_threshold        = 20
    response_time_p95_threshold = 3
    evaluation_periods          = 5
    datapoints_to_alarm         = 3
    cpu_threshold               = null
    memory_threshold            = null
    healthy_hosts_alarm         = false
    sns_topic_arn               = "arn:aws:sns:us-east-1:000000000000:shop-alerts"
    tags                        = {}
  }
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.metric) == 2 && length(aws_cloudwatch_metric_alarm.running_tasks) == 2
    error_message = "null thresholds and healthy_hosts_alarm = false drop those alarms"
  }
  assert {
    condition = (
      aws_cloudwatch_metric_alarm.metric["web-target-5xx"].threshold == 20 &&
      aws_cloudwatch_metric_alarm.metric["web-target-5xx"].evaluation_periods == 5 &&
      aws_cloudwatch_metric_alarm.metric["web-target-5xx"].datapoints_to_alarm == 3
    )
    error_message = "thresholds and evaluation settings must be applied"
  }
  assert {
    condition = (
      tolist(aws_cloudwatch_metric_alarm.running_tasks["web"].alarm_actions)[0] == "arn:aws:sns:us-east-1:000000000000:shop-alerts" &&
      tolist(aws_cloudwatch_metric_alarm.metric["web-target-5xx"].ok_actions)[0] == "arn:aws:sns:us-east-1:000000000000:shop-alerts"
    )
    error_message = "the SNS topic must be notified on ALARM and on OK"
  }
  assert {
    condition     = aws_cloudwatch_metric_alarm.metric["web-target-5xx"].tags["app"] == "shop"
    error_message = "the app tag defaults to name"
  }
}

run "load_balancers_only" {
  command = plan
  variables {
    cluster_name = null
    services     = []
  }
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.metric) == 3 && length(aws_cloudwatch_metric_alarm.running_tasks) == 0
    error_message = "without services only the load balancer alarms exist"
  }
}

run "services_need_a_cluster" {
  command = plan
  variables {
    cluster_name = null
  }
  expect_failures = [aws_cloudwatch_metric_alarm.metric, aws_cloudwatch_metric_alarm.running_tasks, aws_cloudwatch_metric_alarm.min_running_tasks]
}

run "invalid_inputs_are_rejected" {
  command = plan
  variables {
    name                = "Shop_App"
    cpu_threshold       = 150
    period              = 90
    datapoints_to_alarm = 9
  }
  expect_failures = [var.name, var.cpu_threshold, var.period, var.datapoints_to_alarm]
}

run "bedrock_spend_alarm" {
  command = plan
  variables {
    bedrock_spend = {
      service                = "web"
      usd_per_hour_threshold = 0.19
      models = {
        "nova-micro" = { model_id = "amazon.nova-micro-v1:0", input_usd_per_million = 0.035, output_usd_per_million = 0.14 }
        "nova-pro"   = { model_id = "amazon.nova-pro-v1:0", input_usd_per_million = 0.8, output_usd_per_million = 3.2 }
      }
    }
  }
  assert {
    condition = (
      aws_cloudwatch_metric_alarm.bedrock_spend[0].alarm_name == "shop-web-bedrock-spend" &&
      aws_cloudwatch_metric_alarm.bedrock_spend[0].threshold == 0.19 &&
      aws_cloudwatch_metric_alarm.bedrock_spend[0].tags["app"] == "shop" &&
      aws_cloudwatch_metric_alarm.bedrock_spend[0].tags["service"] == "web" &&
      aws_cloudwatch_metric_alarm.bedrock_spend[0].treat_missing_data == "notBreaching"
    )
    error_message = "spend alarm: name, threshold or tags wrong (infra-pilot watch needs the <name>- prefix and the app tag)"
  }
  assert {
    condition = anytrue([for q in aws_cloudwatch_metric_alarm.bedrock_spend[0].metric_query :
      q.id == "spend" && q.return_data &&
    q.expression == "(FILL(in0, 0) * 0.035 + FILL(out0, 0) * 0.14 + FILL(in1, 0) * 0.8 + FILL(out1, 0) * 3.2) / 1000000 * 3600 / 300"])
    error_message = "spend expression must be tokens x price per million, scaled to USD per hour"
  }
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.bedrock_spend[0].metric_query) == 5
    error_message = "want 2 models x (input, output) token metrics + 1 expression"
  }
  assert {
    condition     = contains(keys(output.alarm_arns), "web-bedrock-spend") && output.alarm_names["web-bedrock-spend"] == "shop-web-bedrock-spend"
    error_message = "the spend alarm must be in alarm_arns / alarm_names (dashboards take its ARN from there)"
  }
}

run "no_spend_alarm_by_default" {
  command = plan
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.bedrock_spend) == 0
    error_message = "no spend alarm unless bedrock_spend is set"
  }
}
