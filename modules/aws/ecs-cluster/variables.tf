variable "name" {
  description = "Cluster name."
  type        = string
}
variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
