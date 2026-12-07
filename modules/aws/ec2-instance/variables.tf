variable "name" {
  description = "Instance name."
  type        = string
}

variable "ami" {
  description = "AMI ID, or resolve:ssm:<parameter name> (resolved through SSM). On the local emulator, aliases such as ami-amazonlinux2023 map to Docker images."
  type        = string
}

variable "instance_type" {
  description = "Instance type."
  type        = string
  default     = "t3.micro"
}

variable "vpc_id" {
  description = "VPC (module vpc-network output vpc_id)."
  type        = string
}

variable "subnet_id" {
  description = "Private subnet (one of module vpc-network output subnet_ids)."
  type        = string
}

variable "app_port" {
  description = "Port the application listens on; opened only to the VPC CIDR. Null opens nothing."
  type        = number
  default     = null
}

variable "container_image" {
  description = "Container image to run with Docker at boot on app_port. Ignored when user_data is set."
  type        = string
  default     = null
}

variable "user_data" {
  description = "Custom bootstrap script (overrides the container bootstrap)."
  type        = string
  default     = null
}

variable "associate_public_ip" {
  description = "Give the instance a public IP (not recommended; put a load balancer in front instead)."
  type        = bool
  default     = false
}

variable "additional_security_group_ids" {
  description = "Extra security groups, e.g. one that allows traffic from a load balancer."
  type        = list(string)
  default     = []
}

variable "enable_ssm" {
  description = "Attach AmazonSSMManagedInstanceCore for Session Manager access (no SSH keys or port 22)."
  type        = bool
  default     = true
}

variable "root_volume_size" {
  description = "Root volume size in GiB."
  type        = number
  default     = 20
}

variable "configure_root_volume" {
  description = "Manage the root volume (encrypted gp3, kms_key_arn). Keep true on AWS; false only for local emulators whose AMIs have no block-device mappings (Floci)."
  type        = bool
  default     = true
}

variable "kms_key_arn" {
  description = "Customer-managed KMS key for the root volume (module kms-key output key_arn)."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
