variable "name" {
  description = "Name prefix for all resources (usually the application name)."
  type        = string
}
variable "cidr" {
  description = "VPC CIDR block."
  type        = string
  default     = "10.40.0.0/16"
}
variable "azs" {
  description = "Availability zones for the subnets. Null (default) uses the first az_count available zones of the provider's region."
  type        = list(string)
  default     = null
}
variable "log_retention_days" {
  description = "Retention for VPC flow logs."
  type        = number
  default     = 365
}
variable "kms_key_arn" {
  description = "Optional KMS key for log encryption."
  type        = string
  default     = null
}
variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}

variable "public_subnets" {
  description = "Create public subnets (for internet-facing load balancers), an internet gateway and one NAT gateway for private workloads. Required on real AWS; not needed on the emulator."
  type        = bool
  default     = false
}

variable "gateway_endpoints" {
  description = "Gateway VPC endpoints to create (\"dynamodb\", \"s3\"): free private access for workloads without a NAT gateway, e.g. Lambda in a VPC."
  type        = list(string)
  default     = []
}
