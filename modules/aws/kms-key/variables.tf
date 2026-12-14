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
variable "allow_cloudfront_decrypt" {
  description = "Let CloudFront (Origin Access Control) decrypt objects encrypted with this key, for a static site in an SSE-KMS bucket. Limited to distributions of this account."
  type        = bool
  default     = false
}
