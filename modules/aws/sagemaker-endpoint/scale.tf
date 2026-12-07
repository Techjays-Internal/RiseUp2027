# Application Auto Scaling of the production variant (only when autoscaling_max_count is set).
locals {
  autoscaling = var.autoscaling_max_count != null
  as_min      = coalesce(var.autoscaling_min_count, var.initial_instance_count)
}

resource "aws_appautoscaling_target" "this" {
  count              = local.autoscaling ? 1 : 0
  service_namespace  = "sagemaker"
  scalable_dimension = "sagemaker:variant:DesiredInstanceCount"
  resource_id        = "endpoint/${aws_sagemaker_endpoint.this.name}/variant/AllTraffic"
  min_capacity       = local.as_min
  max_capacity       = var.autoscaling_max_count
  tags               = var.tags

  lifecycle {
    precondition {
      condition     = local.as_min >= 1 && local.as_min <= coalesce(var.autoscaling_max_count, local.as_min)
      error_message = "autoscaling_min_count (or initial_instance_count) must be at least 1 and not exceed autoscaling_max_count."
    }
  }
}

resource "aws_appautoscaling_policy" "this" {
  count              = local.autoscaling ? 1 : 0
  name               = "${var.name}-invocations"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.this[0].service_namespace
  scalable_dimension = aws_appautoscaling_target.this[0].scalable_dimension
  resource_id        = aws_appautoscaling_target.this[0].resource_id

  target_tracking_scaling_policy_configuration {
    target_value       = var.autoscaling_invocations_per_instance
    scale_in_cooldown  = var.autoscaling_scale_in_cooldown
    scale_out_cooldown = var.autoscaling_scale_out_cooldown
    predefined_metric_specification {
      predefined_metric_type = "SageMakerVariantInvocationsPerInstance"
    }
  }
}
