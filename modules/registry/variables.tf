variable "name" {
  description = "Environment resource prefix, for example \"bos-dev\". Repositories are <name>/<image>."
  type        = string

  validation {
    condition     = can(regex("^bos-[a-z0-9-]+$", var.name))
    error_message = "The name must look like bos-<env>."
  }
}

variable "images" {
  description = "The images BOS builds (the <image> in docker-compose.yml's bos-v15-<image>:v1.5)."
  type        = list(string)
  default     = ["memory", "brain", "salesops", "mission-control"]

  validation {
    condition     = length(var.images) > 0 && alltrue([for i in var.images : can(regex("^[a-z][a-z0-9-]*$", i))])
    error_message = "Image names are lower-case letters, digits and hyphens."
  }
}

variable "kms_key_arn" {
  description = "The environment's KMS key: encrypts the images at rest."
  type        = string
}

variable "keep_images" {
  description = "Images kept per repository (newest first): the releases you can roll back to without a rebuild."
  type        = number
  default     = 5

  validation {
    condition     = var.keep_images >= 2 && var.keep_images <= 50
    error_message = "Keep between 2 (the current release and one to roll back to) and 50 images."
  }
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
