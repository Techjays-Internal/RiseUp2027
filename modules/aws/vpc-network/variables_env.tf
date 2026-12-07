# Environment-shaping inputs (non-breaking: defaults keep the previous behaviour).

variable "az_count" {
  description = "Number of availability zones to use when azs is null (zones are taken from the provider's region)."
  type        = number
  default     = 2
  validation {
    condition     = var.az_count >= 1 && var.az_count <= 6
    error_message = "az_count must be between 1 and 6."
  }
}

variable "nat_gateway_per_az" {
  description = "With public_subnets = true: one NAT gateway per availability zone (production, zone-redundant egress) instead of a single shared NAT gateway (default, cheaper)."
  type        = bool
  default     = false
}
