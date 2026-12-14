variable "project_id" {
  description = "GCP project that owns the network."
  type        = string
}

variable "name" {
  description = "Network name, lowercase with hyphens."
  type        = string
}

variable "region" {
  description = "Region for the subnet, router and NAT."
  type        = string
}

variable "subnet_cidr" {
  description = "Primary CIDR of the regional subnet."
  type        = string
}

variable "enable_private_services_access" {
  description = "Reserve a range and peer with servicenetworking, needed for a private-IP Cloud SQL."
  type        = bool
  default     = true
}

variable "psa_prefix_length" {
  description = "Prefix length of the private services access range."
  type        = number
  default     = 20
}

variable "enable_nat" {
  description = "Create a Cloud Router and Cloud NAT for outbound internet from private workloads."
  type        = bool
  default     = false
}
