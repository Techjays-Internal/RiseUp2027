variable "name" {
  description = "Name prefix, for example \"bos-dev\". The group is \"<name>-host\"."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.name))
    error_message = "The name must be 3-31 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "vpc_id" {
  description = "VPC the group belongs to."
  type        = string
}

variable "ingress_cidrs" {
  description = "Who may reach 80 and 443. Everyone by default (Caddy needs 80 for the ACME challenge); narrow it if you can."
  type        = list(string)
  default     = ["0.0.0.0/0"]

  validation {
    condition     = alltrue([for c in var.ingress_cidrs : can(cidrnetmask(c))])
    error_message = "Every ingress CIDR must be an IPv4 CIDR such as 203.0.113.0/24."
  }
}

variable "enable_http3" {
  description = "Also open 443/udp for HTTP/3, as docker-compose.server.yml publishes it."
  type        = bool
  default     = true
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
