variable "project_id" {
  description = "GCP project for the bucket."
  type        = string
}

variable "name" {
  description = "Globally unique bucket name."
  type        = string
}

variable "location" {
  description = "Bucket location (region or multi-region)."
  type        = string
}

variable "versioning" {
  description = "Keep previous object versions."
  type        = bool
  default     = true
}

variable "noncurrent_versions_kept" {
  description = "Previous versions kept per object before the oldest is deleted."
  type        = number
  default     = 5
}

variable "force_destroy" {
  description = "Allow deleting the bucket while it still holds objects. Only for throwaway environments."
  type        = bool
  default     = false
}

variable "iam" {
  description = "Bucket-level IAM bindings."
  type = list(object({
    role   = string
    member = string
  }))
  default = []
}

variable "labels" {
  description = "Labels applied to the bucket."
  type        = map(string)
  default     = {}
}
