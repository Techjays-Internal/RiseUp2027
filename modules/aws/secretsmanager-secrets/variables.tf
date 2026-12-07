variable "prefix" {
  description = "Secret name prefix, e.g. <app>/<env>."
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
variable "kms_key_arn" {
  description = "Optional KMS key."
  type        = string
  default     = null
}
variable "recovery_window_in_days" {
  description = "0 deletes immediately (development); 7-30 in production."
  type        = number
  default     = 0
}
variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
