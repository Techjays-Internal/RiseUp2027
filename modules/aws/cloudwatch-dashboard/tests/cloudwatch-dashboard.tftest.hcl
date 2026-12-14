# Offline plan tests (mock provider: no emulator or credentials needed).
mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "eu-west-1" }
  }
}

variables {
  name         = "llm-gateway-demo"
  cluster_name = "llm-gateway-demo"
  services     = ["gateway", "model"]
  load_balancers = {
    gateway = {
      alb_arn          = "arn:aws:elasticloadbalancing:us-east-1:000000000000:loadbalancer/app/llm-gw/fedcba9876543210"
      target_group_arn = "targetgroup/llm-gw-tg/0123456789abcdef"
    }
  }
  bedrock_models = {
    nova-micro = { model_id = "amazon.nova-micro-v1:0", input_usd_per_million = 0.035, output_usd_per_million = 0.14 }
    qwen3-32b  = { model_id = "qwen.qwen3-32b-v1:0", input_usd_per_million = 0.15, output_usd_per_million = 0.60 }
  }
  self_hosted_usd_per_hour = 0.19
  bench_routes             = ["finance-local", "nova-micro"]
  alarm_arns               = ["arn:aws:cloudwatch:us-east-1:000000000000:alarm:llm-gateway-demo-gateway-target-5xx"]
}

run "full_dashboard" {
  command = plan
  assert {
    condition     = output.widget_count == 1 + 3 + 3 + 3 + 2 + 2
    error_message = "want alarm + 3 load balancer + 3 ECS + 3 Bedrock + 2 cost + 2 benchmark widgets"
  }
  assert {
    condition = (
      strcontains(aws_cloudwatch_dashboard.this.dashboard_body, "app/llm-gw/fedcba9876543210") &&
      strcontains(aws_cloudwatch_dashboard.this.dashboard_body, "InvocationLatency") &&
      strcontains(aws_cloudwatch_dashboard.this.dashboard_body, "FILL(in0,0) * 0.035") &&
      strcontains(aws_cloudwatch_dashboard.this.dashboard_body, "InfraPilot/LLMBench")
    )
    error_message = "dashboard body is missing expected metrics"
  }
  assert {
    # CloudWatch requires every metrics entry to be an array (a metric row or [ { expression } ]).
    condition = alltrue([
      for w in jsondecode(aws_cloudwatch_dashboard.this.dashboard_body).widgets :
      alltrue([for m in try(w.properties.metrics, []) : can(m[0])])
    ])
    error_message = "every metrics entry must be an array, not a flattened string"
  }
}

run "minimal_dashboard_only_ecs" {
  command = plan
  variables {
    load_balancers           = {}
    bedrock_models           = {}
    self_hosted_usd_per_hour = 0
    bench_routes             = []
    alarm_arns               = []
  }
  assert {
    condition     = output.widget_count == 3
    error_message = "only the 3 ECS widgets are expected"
  }
}

run "services_need_cluster" {
  command = plan
  variables {
    cluster_name = null
  }
  expect_failures = [var.services]
}

run "region_from_provider" {
  command = plan
  assert {
    condition = (
      alltrue([for w in jsondecode(aws_cloudwatch_dashboard.this.dashboard_body).widgets : try(w.properties.region, "eu-west-1") == "eu-west-1"]) &&
      startswith(output.dashboard_url, "https://eu-west-1.console.aws.amazon.com/")
    )
    error_message = "without region the dashboard must use the provider's region"
  }
}

run "region_override" {
  command = plan
  variables {
    region = "us-west-2"
  }
  assert {
    condition     = startswith(output.dashboard_url, "https://us-west-2.console.aws.amazon.com/")
    error_message = "an explicit region must be used for the charts"
  }
}

run "key_alarms_widget_first" {
  command = plan
  variables {
    key_alarm_arns = [
      "arn:aws:cloudwatch:us-east-1:000000000000:alarm:llm-gateway-demo-gateway-response-time-p95",
      "arn:aws:cloudwatch:us-east-1:000000000000:alarm:llm-gateway-demo-gateway-bedrock-spend",
    ]
  }
  assert {
    condition     = output.widget_count == 2 + 3 + 3 + 3 + 2 + 2
    error_message = "want key alarms + alarms + the other widgets"
  }
  assert {
    condition = (
      jsondecode(aws_cloudwatch_dashboard.this.dashboard_body).widgets[0].type == "alarm" &&
      length(jsondecode(aws_cloudwatch_dashboard.this.dashboard_body).widgets[0].properties.alarms) == 2 &&
      strcontains(jsondecode(aws_cloudwatch_dashboard.this.dashboard_body).widgets[0].properties.alarms[1], "bedrock-spend")
    )
    error_message = "the key alarms (p95 latency, spend) must be the first widget"
  }
}
