variable "project_id" {
  description = "GCP project for the repository."
  type        = string
}

variable "region" {
  description = "Repository location."
  type        = string
}

variable "name" {
  description = "Repository ID."
  type        = string
}

variable "keep_count" {
  description = "Most recent image versions always kept, whatever their age."
  type        = number
  default     = 10
}

variable "reader_members" {
  description = "IAM members allowed to pull images."
  type        = list(string)
  default     = []
}

variable "labels" {
  description = "Labels applied to the repository."
  type        = map(string)
  default     = {}
}
