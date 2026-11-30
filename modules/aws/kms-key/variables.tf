variable "name" {
  description = "Key alias (usually the application name)."
  type        = string
}
variable "deletion_window_in_days" {
  description = "Waiting period before key deletion (7-30)."
  type        = number
  default     = 7
}
variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
