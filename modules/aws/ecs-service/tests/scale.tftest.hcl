# Offline plan tests of the scaling inputs (mock providers: no emulator or credentials needed).
mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}
mock_provider "random" {}

variables {
  name               = "web"
  cluster_arn        = "arn:aws:ecs:us-east-1:000000000000:cluster/shop"
  cluster_name       = "shop"
  image              = "nginx:1.27"
  port               = 80
  subnet_ids         = ["subnet-a", "subnet-b"]
  security_group_ids = ["sg-1"]
  namespace_id       = "ns-1"
}

run "defaults_create_no_autoscaling" {
  command = plan
  assert {
    condition     = length(aws_appautoscaling_target.this) == 0 && length(aws_appautoscaling_policy.this) == 0
    error_message = "autoscaling resources must not exist unless autoscaling_max_count is set"
  }
  assert {
    condition     = length(aws_ecs_service.this.deployment_circuit_breaker) == 0
    error_message = "the circuit breaker is off by default"
  }
  assert {
    condition     = aws_ecs_service.this.deployment_minimum_healthy_percent == 50 && aws_ecs_service.this.deployment_maximum_percent == 200
    error_message = "deployment bounds changed"
  }
  assert {
    condition     = aws_ecs_service.this.desired_count == 1 && output.autoscaling_enabled == false
    error_message = "desired_count default changed"
  }
}

run "autoscaling_cpu_memory_requests" {
  command = plan
  variables {
    desired_count                   = 2
    autoscaling_max_count           = 6
    autoscaling_memory_target       = 75
    autoscaling_requests_per_target = 500
    target_group_arn                = "arn:aws:elasticloadbalancing:us-east-1:000000000000:targetgroup/shop-web-tg/0123456789abcdef"
    autoscaling_alb_arn             = "arn:aws:elasticloadbalancing:us-east-1:000000000000:loadbalancer/app/shop-web/fedcba9876543210"
    deployment_circuit_breaker      = true
  }
  assert {
    condition     = aws_appautoscaling_target.this[0].min_capacity == 2 && aws_appautoscaling_target.this[0].max_capacity == 6
    error_message = "min defaults to desired_count, max from autoscaling_max_count"
  }
  assert {
    condition     = aws_appautoscaling_target.this[0].resource_id == "service/shop/web"
    error_message = "wrong scalable resource"
  }
  assert {
    condition     = toset(keys(aws_appautoscaling_policy.this)) == toset(["cpu", "memory", "requests"])
    error_message = "expected CPU, memory and request-count policies"
  }
  assert {
    condition     = aws_appautoscaling_policy.this["requests"].target_tracking_scaling_policy_configuration[0].predefined_metric_specification[0].resource_label == "app/shop-web/fedcba9876543210/targetgroup/shop-web-tg/0123456789abcdef"
    error_message = "wrong ALB resource label"
  }
  assert {
    condition     = aws_ecs_service.this.deployment_circuit_breaker[0].rollback == true
    error_message = "circuit breaker must roll back"
  }
}

run "min_above_max_is_rejected" {
  command = plan
  variables {
    autoscaling_min_count = 5
    autoscaling_max_count = 2
  }
  expect_failures = [aws_appautoscaling_target.this]
}

run "upstream_requests_policy" {
  command = plan
  variables {
    autoscaling_max_count  = 3
    autoscaling_cpu_target = null
    autoscaling_upstream_requests = {
      alb_arn           = "arn:aws:elasticloadbalancing:us-east-1:000000000000:loadbalancer/app/shop-gw/fedcba9876543210"
      target_group_arn  = "arn:aws:elasticloadbalancing:us-east-1:000000000000:targetgroup/shop-gw-tg/0123456789abcdef"
      requests_per_task = 100
    }
  }
  assert {
    condition     = length(aws_appautoscaling_policy.this) == 0 && length(aws_appautoscaling_policy.upstream) == 1
    error_message = "only the upstream request policy is expected when the CPU target is null"
  }
  assert {
    condition     = aws_appautoscaling_target.this[0].min_capacity == 1 && aws_appautoscaling_target.this[0].max_capacity == 3
    error_message = "min defaults to desired_count (1), max 3"
  }
  assert {
    condition     = aws_appautoscaling_policy.upstream[0].target_tracking_scaling_policy_configuration[0].target_value == 100
    error_message = "target must be requests_per_task"
  }
  assert {
    condition = anytrue([for m in aws_appautoscaling_policy.upstream[0].target_tracking_scaling_policy_configuration[0].customized_metric_specification[0].metrics :
    m.id == "per_task" && m.expression == "requests / tasks" && m.return_data])
    error_message = "the policy must track requests / tasks"
  }
}

run "upstream_ignored_without_autoscaling" {
  command = plan
  variables {
    autoscaling_upstream_requests = {
      alb_arn           = "app/shop-gw/fedcba9876543210"
      target_group_arn  = "targetgroup/shop-gw-tg/0123456789abcdef"
      requests_per_task = 100
    }
  }
  assert {
    condition     = length(aws_appautoscaling_policy.upstream) == 0
    error_message = "no policy without autoscaling_max_count"
  }
}
