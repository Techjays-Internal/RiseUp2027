variable "name" {
  description = "Cluster name."
  type        = string
}

variable "kubernetes_version" {
  description = "Kubernetes version of the control plane."
  type        = string
  default     = "1.34"
}

variable "subnet_ids" {
  description = "Private subnets for the control-plane ENIs and nodes (module vpc-network output subnet_ids)."
  type        = list(string)
}

variable "security_group_ids" {
  description = "Extra security groups for the control-plane ENIs (module vpc-network output security_group_id)."
  type        = list(string)
  default     = []
}

variable "public_endpoint" {
  description = "Expose the Kubernetes API publicly (restricted to public_access_cidrs). Private only by default."
  type        = bool
  default     = false
}

variable "public_access_cidrs" {
  description = "CIDRs allowed to reach the public API endpoint when public_endpoint is true."
  type        = list(string)
  default     = []
}

variable "kms_key_arn" {
  description = "Customer-managed KMS key for Kubernetes Secrets encryption and control-plane logs (module kms-key output key_arn)."
  type        = string
}

variable "log_retention_days" {
  description = "Retention of control-plane logs."
  type        = number
  default     = 365
}

variable "node_group_enabled" {
  description = "Create a managed node group."
  type        = bool
  default     = true
}

variable "node_instance_types" {
  description = "Instance types for the managed node group."
  type        = list(string)
  default     = ["t4g.medium"] # Graviton: images built on Apple Silicon are arm64
}

variable "node_desired_size" {
  description = "Desired number of nodes."
  type        = number
  default     = 1
}

variable "node_min_size" {
  description = "Minimum number of nodes."
  type        = number
  default     = 1
}

variable "node_max_size" {
  description = "Maximum number of nodes."
  type        = number
  default     = 3
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}

variable "admin_role_arn" {
  description = "IAM role granted cluster admin through an EKS access entry (infra-pilot: local.k8s_admin_role_arn)."
  type        = string
  default     = null
}

variable "kubeconfig_env" {
  description = "Environment for `aws eks get-token` in the kubeconfig output (infra-pilot: local.k8s_exec_env; empty on real AWS)."
  type        = map(string)
  default     = {}
}

variable "node_ami_type" {
  description = "Node AMI type; must match the instance architecture (AL2023_ARM_64_STANDARD for Graviton, AL2023_x86_64_STANDARD for x86)."
  type        = string
  default     = "AL2023_ARM_64_STANDARD"
}

variable "ebs_csi_driver" {
  description = "Install the EBS CSI driver add-on (persistent volumes for StatefulSets). Not available on the emulator."
  type        = bool
  default     = true
}
