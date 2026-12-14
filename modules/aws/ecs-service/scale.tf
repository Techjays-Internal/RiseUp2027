# Application Auto Scaling for the service (only when autoscaling_max_count is set).
#
# desired_count stays managed by Terraform: each apply resets the running count to desired_count
# (within min..max) and target tracking moves it again from there. Set desired_count equal to the
# minimum so an apply never scales a busy service down below what it needs.
locals {
  autoscaling = var.autoscaling_max_count != null
  as_min      = coalesce(var.autoscaling_min_count, var.desired_count)
  # ALBRequestCountPerTarget needs "app/<lb>/<id>/targetgroup/<tg>/<id>".
  request_policy = local.autoscaling && var.autoscaling_requests_per_target != null && var.autoscaling_alb_arn != null && var.target_group_arn != null
  resource_label = local.request_policy ? "${element(split(":loadbalancer/", var.autoscaling_alb_arn), 1)}/${element(split(":", var.target_group_arn), 5)}" : null
  as_policies = { for k, v in {
    cpu      = { metric = "ECSServiceAverageCPUUtilization", target = var.autoscaling_cpu_target, label = null }
    memory   = { metric = "ECSServiceAverageMemoryUtilization", target = var.autoscaling_memory_target, label = null }
    requests = { metric = "ALBRequestCountPerTarget", target = var.autoscaling_requests_per_target, label = local.resource_label }
  } : k => v if local.autoscaling && v.target != null && (k != "requests" || local.request_policy) }

  # Upstream request policy (model server behind a gateway): ARN suffixes CloudWatch uses as dimensions.
  upstream = local.autoscaling && var.autoscaling_upstream_requests != null ? {
    lb     = regex("(app/[^/]+/[^/]+)$", var.autoscaling_upstream_requests.alb_arn)[0]
    tg     = regex("(targetgroup/[^/]+/[^/]+)$", var.autoscaling_upstream_requests.target_group_arn)[0]
    target = var.autoscaling_upstream_requests.requests_per_task
  } : null
}

resource "aws_appautoscaling_target" "this" {
  count              = local.autoscaling ? 1 : 0
  service_namespace  = "ecs"
  scalable_dimension = "ecs:service:DesiredCount"
  resource_id        = "service/${var.cluster_name}/${aws_ecs_service.this.name}"
  min_capacity       = local.as_min
  max_capacity       = var.autoscaling_max_count
  tags               = var.tags

  lifecycle {
    precondition {
      condition     = local.as_min <= coalesce(var.autoscaling_max_count, local.as_min)
      error_message = "autoscaling_min_count (or desired_count) must not exceed autoscaling_max_count."
    }
    precondition {
      condition     = var.autoscaling_requests_per_target == null || (var.autoscaling_alb_arn != null && var.target_group_arn != null)
      error_message = "autoscaling_requests_per_target needs target_group_arn and autoscaling_alb_arn."
    }
  }
}

resource "aws_appautoscaling_policy" "this" {
  for_each           = local.as_policies
  name               = "${var.name}-${each.key}"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.this[0].service_namespace
  scalable_dimension = aws_appautoscaling_target.this[0].scalable_dimension
  resource_id        = aws_appautoscaling_target.this[0].resource_id

  target_tracking_scaling_policy_configuration {
    target_value       = each.value.target
    scale_in_cooldown  = var.autoscaling_scale_in_cooldown
    scale_out_cooldown = var.autoscaling_scale_out_cooldown
    predefined_metric_specification {
      predefined_metric_type = each.value.metric
      resource_label         = each.value.label
    }
  }
}

# Requests per running task of THIS service, counted on the upstream load balancer:
# RequestCount(upstream target group, Sum per minute) / RunningTaskCount(this service, Container Insights).
resource "aws_appautoscaling_policy" "upstream" {
  count              = local.upstream == null ? 0 : 1
  name               = "${var.name}-upstream-requests"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.this[0].service_namespace
  scalable_dimension = aws_appautoscaling_target.this[0].scalable_dimension
  resource_id        = aws_appautoscaling_target.this[0].resource_id

  target_tracking_scaling_policy_configuration {
    target_value       = local.upstream.target
    scale_in_cooldown  = var.autoscaling_scale_in_cooldown
    scale_out_cooldown = var.autoscaling_scale_out_cooldown

    customized_metric_specification {
      metrics {
        id          = "per_task"
        expression  = "requests / tasks"
        label       = "Upstream requests per ${var.name} task per minute"
        return_data = true
      }
      metrics {
        id          = "requests"
        return_data = false
        metric_stat {
          stat = "Sum"
          metric {
            namespace   = "AWS/ApplicationELB"
            metric_name = "RequestCount"
            dimensions {
              name  = "LoadBalancer"
              value = local.upstream.lb
            }
            dimensions {
              name  = "TargetGroup"
              value = local.upstream.tg
            }
          }
        }
      }
      metrics {
        id          = "tasks"
        return_data = false
        metric_stat {
          stat = "Average"
          metric {
            namespace   = "ECS/ContainerInsights"
            metric_name = "RunningTaskCount"
            dimensions {
              name  = "ClusterName"
              value = var.cluster_name
            }
            dimensions {
              name  = "ServiceName"
              value = aws_ecs_service.this.name
            }
          }
        }
      }
    }
  }
}
