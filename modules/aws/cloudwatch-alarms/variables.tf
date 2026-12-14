variable "name" {
  description = "Deployment name (the app, e.g. \"shop\" or \"shop-staging\"). Every alarm is named \"<name>-<service>-<check>\" and tagged app = <name>; `infra-pilot watch <name>` finds the alarms by both."
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{0,62}$", var.name))
    error_message = "name must be lowercase letters, digits and hyphens (max 63 characters)."
  }
}

variable "cluster_name" {
  description = "ECS cluster of the services (module ecs-cluster output name). Required when services is not empty."
  type        = string
  default     = null
}

variable "services" {
  description = "ECS service names to watch (the ecs-service module's name input, one per spec service). Each gets a running-tasks alarm and, when their thresholds are set, CPU and memory alarms."
  type        = list(string)
  default     = []
  validation {
    condition     = length(var.services) == length(distinct(var.services))
    error_message = "services must not repeat a name."
  }
}

variable "load_balancers" {
  description = "Public load balancers to watch: service name => { alb_arn, target_group_arn }. Either value may be the full ARN (module alb-load-balancer outputs arn and target_group_arn) or its ARN suffix (app/<name>/<id>, targetgroup/<name>/<id>). Each gets target 5XX, p95 response time and healthy-host alarms."
  type = map(object({
    alb_arn          = string
    target_group_arn = string
  }))
  default = {}
}

variable "target_5xx_threshold" {
  description = "Alarm when the targets return more than this many HTTP 5XX responses in one period (HTTPCode_Target_5XX_Count, Sum)."
  type        = number
  default     = 5
  validation {
    condition     = var.target_5xx_threshold >= 0
    error_message = "target_5xx_threshold must be 0 or more."
  }
}

variable "response_time_p95_threshold" {
  description = "Alarm when the p95 target response time (TargetResponseTime, seconds) is above this value."
  type        = number
  default     = 1.5
  validation {
    condition     = var.response_time_p95_threshold > 0
    error_message = "response_time_p95_threshold must be greater than 0 seconds."
  }
}

variable "healthy_hosts_alarm" {
  description = "Alarm when a load-balanced service has no healthy target (HealthyHostCount < 1): catches a service scaled to zero, which raises no target 5XX."
  type        = bool
  default     = true
}

variable "running_tasks_alarm" {
  description = "Alarm when a service runs fewer tasks than desired (Container Insights RunningTaskCount < DesiredTaskCount; the ecs-cluster module enables Container Insights)."
  type        = bool
  default     = true
}

variable "cpu_threshold" {
  description = "Alarm when a service's average CPU utilisation (AWS/ECS CPUUtilization, percent) is above this value; null = no CPU alarm."
  type        = number
  default     = 85
  validation {
    condition     = var.cpu_threshold == null || (try(var.cpu_threshold > 0 && var.cpu_threshold <= 100, false))
    error_message = "cpu_threshold must be between 0 and 100 percent, or null."
  }
}

variable "memory_threshold" {
  description = "Alarm when a service's average memory utilisation (AWS/ECS MemoryUtilization, percent) is above this value; null = no memory alarm."
  type        = number
  default     = 85
  validation {
    condition     = var.memory_threshold == null || (try(var.memory_threshold > 0 && var.memory_threshold <= 100, false))
    error_message = "memory_threshold must be between 0 and 100 percent, or null."
  }
}

variable "period" {
  description = "Length of one evaluation period in seconds (60 or a multiple of 60)."
  type        = number
  default     = 60
  validation {
    condition     = var.period >= 60 && var.period % 60 == 0
    error_message = "period must be 60 or a multiple of 60 seconds."
  }
}

variable "evaluation_periods" {
  description = "Number of periods evaluated before an alarm changes state."
  type        = number
  default     = 3
  validation {
    condition     = var.evaluation_periods >= 1
    error_message = "evaluation_periods must be at least 1."
  }
}

variable "datapoints_to_alarm" {
  description = "Breaching periods (out of evaluation_periods) that raise the alarm; null = all of them."
  type        = number
  default     = null
  validation {
    condition     = var.datapoints_to_alarm == null || try(var.datapoints_to_alarm >= 1 && var.datapoints_to_alarm <= var.evaluation_periods, false)
    error_message = "datapoints_to_alarm must be between 1 and evaluation_periods, or null."
  }
}

variable "sns_topic_arn" {
  description = "SNS topic notified when an alarm enters ALARM and when it returns to OK (module sns-topic output topic_arn); null = no notification (infra-pilot watch polls the alarm state)."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags applied to every alarm. The module adds app = name (unless tags sets app) and service = <service> on each alarm."
  type        = map(string)
  default     = {}
}

variable "min_running_tasks" {
  description = "Alarm when a service runs fewer tasks than this (Container Insights RunningTaskCount < min_running_tasks). Catches a service scaled to zero, which the desired-vs-running alarm cannot see (desired is 0 too) and which may raise no target 5XX (the gateway answers 429 or times out). 0 = no alarm."
  type        = number
  default     = 1
  validation {
    condition     = var.min_running_tasks >= 0
    error_message = "min_running_tasks must be 0 or more."
  }
}

variable "bedrock_spend" {
  description = "Spend alarm on the estimated Amazon Bedrock cost of the stack, from the token counts Bedrock publishes (AWS/Bedrock InputTokenCount and OutputTokenCount per ModelId) x the list price per million tokens, as USD per hour. Alarms when it is above usd_per_hour_threshold. service = the spec service that calls Bedrock (tag and alarm name \"<name>-<service>-bedrock-spend\"). At most 5 models (a metric math alarm holds 10 metrics). null (default) = no spend alarm."
  type = object({
    service                = string
    usd_per_hour_threshold = number
    period                 = optional(number, 300)
    models = map(object({
      model_id               = string
      input_usd_per_million  = number
      output_usd_per_million = number
    }))
  })
  default = null
  validation {
    condition = var.bedrock_spend == null || try(
      var.bedrock_spend.usd_per_hour_threshold > 0 && length(var.bedrock_spend.models) >= 1 && length(var.bedrock_spend.models) <= 5 &&
      var.bedrock_spend.period >= 60 && var.bedrock_spend.period % 60 == 0 && var.bedrock_spend.period <= 3600,
    false)
    error_message = "bedrock_spend needs a threshold above 0, 1 to 5 models and a period of 60 to 3600 seconds (multiple of 60)."
  }
}
