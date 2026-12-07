variable "prefix" {
  description = "Secret ID prefix, e.g. <app>-<env>. Secret IDs are <prefix>-<key>."
  type        = string
}

variable "generated" {
  description = "Secrets to generate randomly: key => { length, special }."
  type        = map(object({ length = number, special = bool }))
  default     = {}
}

variable "values" {
  description = "Secrets with a value composed elsewhere (e.g. connection URLs): key => value."
  type        = map(string)
  default     = {}
  sensitive   = true
}

variable "location" {
  description = "Replica location (must match the CMEK key location). Null (default) uses the provider region."
  type        = string
  default     = null
}

variable "kms_key_name" {
  description = "Optional CMEK crypto key (module kms-key output key_name)."
  type        = string
  default     = null
}

variable "project" {
  description = "Project ID. Defaults to the provider project."
  type        = string
  default     = null
}

variable "labels" {
  description = "Labels applied to every resource that supports them."
  type        = map(string)
  default     = {}
}
