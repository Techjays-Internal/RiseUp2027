variable "name" {
  description = "Deployment name (the app, e.g. \"llm-gateway-demo\"). The dashboard is named \"<name>\" (or \"<name>-<suffix>\")."
  type        = string
  validation {
    condition     = can(regex("^[A-Za-z0-9_-]{1,200}$", var.name))
    error_message = "name may contain only letters, digits, - and _."
  }
}

variable "region" {
  description = "Region of the metrics. Null (default) uses the provider's region, which is the deployment's region; set it only to chart another region."
  type        = string
  default     = null
}

variable "cluster_name" {
  description = "ECS cluster of the services (module ecs-cluster output name). Required when services is not empty."
  type        = string
  default     = null
}

variable "services" {
  description = "ECS service names to chart (CPU, memory and running tasks per service)."
  type        = list(string)
  default     = []
  validation {
    condition     = length(var.services) == 0 || var.cluster_name != null
    error_message = "cluster_name is required when services is set."
  }
}

variable "load_balancers" {
  description = "Public load balancers to chart: service name => { alb_arn, target_group_arn } (full ARNs or ARN suffixes), same shape as the cloudwatch-alarms module."
  type = map(object({
    alb_arn          = string
    target_group_arn = string
  }))
  default = {}
}

variable "bedrock_models" {
  description = "Hosted Amazon Bedrock models called by the gateway: display name => { model_id, input_usd_per_million, output_usd_per_million }. Charts invocations, latency, tokens and the estimated cost from token counts (prices from the AWS price list)."
  type = map(object({
    model_id               = string
    input_usd_per_million  = number
    output_usd_per_million = number
  }))
  default = {}
}

variable "self_hosted_usd_per_hour" {
  description = "Hourly cost of the self-hosted stack (Fargate tasks, load balancer, NAT), measured from the bill where possible. Used to chart the self-hosted cost per request = hourly cost / requests in that hour. 0 hides the widget."
  type        = number
  default     = 0
  validation {
    condition     = var.self_hosted_usd_per_hour >= 0
    error_message = "self_hosted_usd_per_hour must be >= 0."
  }
}

variable "bench_routes" {
  description = "Gateway routes measured by the load-test tool (llmops/pipeline/bench.py --emf, namespace InfraPilot/LLMBench). Empty hides the benchmark widgets."
  type        = list(string)
  default     = []
}

variable "bench_concurrency" {
  description = "Concurrency levels charted for the benchmark routes."
  type        = list(string)
  default     = ["1", "4", "16"]
}

variable "alarm_arns" {
  description = "Alarm ARNs to show in an alarm status widget (e.g. the cloudwatch-alarms module's alarm_arns output)."
  type        = list(string)
  default     = []
}

variable "key_alarm_arns" {
  description = "Alarm ARNs shown first, in their own status widget (\"Key alarms\"), e.g. the p95 latency and spend alarms; they may also be listed in alarm_arns."
  type        = list(string)
  default     = []
}

variable "period" {
  description = "Default period of the charts in seconds (60 or a multiple of 60)."
  type        = number
  default     = 60
  validation {
    condition     = var.period >= 60 && var.period % 60 == 0
    error_message = "period must be 60 or a multiple of 60."
  }
}
