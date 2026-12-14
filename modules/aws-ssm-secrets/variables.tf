variable "prefix" {
  description = "Parameter Store prefix, for example /bos-dev. Must not be one of BOS's real prefixes."
  type        = string

  validation {
    condition     = can(regex("^/[a-z0-9-]+$", var.prefix)) && !contains(["/salesops-v15", "/salesops-dev"], var.prefix)
    error_message = "prefix must look like /bos-dev and must not be /salesops-v15 or /salesops-dev."
  }
}

variable "generated" {
  description = "Names whose value Terraform generates (48 random lowercase letters and digits), like scripts/init-env.sh."
  type        = list(string)
  default     = []
}

variable "manual" {
  description = "Names a person or script fills in; created as \"unset\"."
  type        = list(string)
  default     = []
}

variable "plain" {
  description = "Non-secret settings: name to value."
  type        = map(string)
  default     = {}
}

variable "generated_version" {
  description = "Increase by one to regenerate every generated value (a rotation)."
  type        = number
  default     = 1
}

variable "kms_key_id" {
  description = "KMS key for SecureStrings. Null uses the account's aws/ssm key."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags for every parameter."
  type        = map(string)
  default     = {}
}
