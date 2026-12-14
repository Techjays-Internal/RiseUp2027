variable "name" {
  description = "Name prefix, for example bos-staging-model."
  type        = string
}

variable "region" {
  description = "Region the metrics live in (the dashboard's widgets need it)."
  type        = string
}

variable "namespace" {
  description = "CloudWatch namespace the gateway writes to (the gateway's default is BOS/ModelGateway)."
  type        = string
  default     = "BOS/ModelGateway"
}

variable "environment" {
  description = "The gateway's Environment dimension (GATEWAY_ENV), for example staging-model."
  type        = string
}

variable "models" {
  description = "Model names as the gateway routes them (llmops/gateway/routes.yaml): one line per model on each graph."
  type        = list(string)
}

variable "instance_id" {
  description = "The serving host, for its CPU graph. Empty: no host widget."
  type        = string
  default     = ""
}

variable "p95_latency_ms" {
  description = "Alarm when p95 latency across all models stays above this for 3 of 5 minutes."
  type        = number
  default     = 5000
}

variable "hourly_spend_usd" {
  description = "Alarm when hosted-model spend through the gateway passes this in one hour (token prices in routes.yaml)."
  type        = number
  default     = 1
}

variable "error_rate_percent" {
  description = "Alarm when this share of requests fail (5xx from the gateway) for 3 of 5 minutes."
  type        = number
  default     = 5
}

variable "alarm_topic_arn" {
  description = "SNS topic that gets alarm notifications (for example aws-host-alarms' topic_arn)."
  type        = string
}

variable "tags" {
  description = "Tags for every resource."
  type        = map(string)
  default     = {}
}
