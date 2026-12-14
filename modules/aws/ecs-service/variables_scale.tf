# Scaling and deployment-safety inputs. Every default keeps the module's earlier behaviour:
# no autoscaling resources, no circuit breaker, 120 s health-check grace with a load balancer,
# 50 % / 200 % deployment bounds.

variable "autoscaling_max_count" {
  description = "Maximum task count. Setting it turns on Application Auto Scaling for the service (target tracking); null (default) = fixed desired_count, no autoscaling resources."
  type        = number
  default     = null
  validation {
    condition     = var.autoscaling_max_count == null || try(var.autoscaling_max_count >= 1, false)
    error_message = "autoscaling_max_count must be at least 1."
  }
}

variable "autoscaling_min_count" {
  description = "Minimum task count when autoscaling is on (null = desired_count). Must not exceed autoscaling_max_count."
  type        = number
  default     = null
  validation {
    condition     = var.autoscaling_min_count == null || try(var.autoscaling_min_count >= 0, false)
    error_message = "autoscaling_min_count must not be negative."
  }
}

variable "autoscaling_cpu_target" {
  description = "Target average CPU utilisation in percent for the CPU target-tracking policy (null = no CPU policy)."
  type        = number
  default     = 60
}

variable "autoscaling_memory_target" {
  description = "Target average memory utilisation in percent for a memory target-tracking policy (null = none)."
  type        = number
  default     = null
}

variable "autoscaling_requests_per_target" {
  description = "Target ALB requests per task for a request-count policy (null = none). Needs target_group_arn and autoscaling_alb_arn."
  type        = number
  default     = null
}

variable "autoscaling_alb_arn" {
  description = "ARN of the load balancer in front of the service (module alb-load-balancer output arn); used only by the request-count policy."
  type        = string
  default     = null
}

variable "autoscaling_upstream_requests" {
  description = "Request-count policy for a service WITHOUT its own load balancer that serves the requests of a service behind one (e.g. a model server behind a gateway): target requests_per_task = upstream ALB RequestCount per minute / this service's RunningTaskCount (Container Insights). alb_arn and target_group_arn are the upstream's (full ARNs or ARN suffixes). null (default) = none."
  type = object({
    alb_arn           = string
    target_group_arn  = string
    requests_per_task = number
  })
  default = null
  validation {
    condition     = var.autoscaling_upstream_requests == null || try(var.autoscaling_upstream_requests.requests_per_task > 0, false)
    error_message = "autoscaling_upstream_requests.requests_per_task must be greater than 0."
  }
}

variable "autoscaling_scale_in_cooldown" {
  description = "Seconds after a scale-in before another scale-in."
  type        = number
  default     = 300
}

variable "autoscaling_scale_out_cooldown" {
  description = "Seconds after a scale-out before another scale-out."
  type        = number
  default     = 60
}

variable "deployment_circuit_breaker" {
  description = "Stop a deployment whose tasks keep failing and roll back to the last working task definition. false (default) = off."
  type        = bool
  default     = false
}

variable "deployment_minimum_healthy_percent" {
  description = "Lower bound of running tasks during a deployment, in percent of desired_count."
  type        = number
  default     = 50
}

variable "deployment_maximum_percent" {
  description = "Upper bound of running tasks during a deployment, in percent of desired_count."
  type        = number
  default     = 200
}

variable "health_check_grace_period_seconds" {
  description = "Seconds the service ignores load balancer health checks after a task starts (only with target_group_arn)."
  type        = number
  default     = 120
}
