variable "name" {
  description = "Cluster name."
  type        = string
}

variable "location" {
  description = "Region (regional cluster) or zone (zonal cluster). Null (default) uses the provider region (regional cluster)."
  type        = string
  default     = null
}

variable "network" {
  description = "VPC network (module vpc-network output network_name)."
  type        = string
}

variable "subnet" {
  description = "Subnet (module vpc-network output subnet_name)."
  type        = string
}

variable "release_channel" {
  description = "RAPID, REGULAR or STABLE."
  type        = string
  default     = "REGULAR"
}

variable "private_endpoint" {
  description = "Make the control plane reachable only from inside the VPC (production)."
  type        = bool
  default     = false
}

variable "master_cidr" {
  description = "/28 range for the control plane."
  type        = string
  default     = "172.16.0.0/28"
}

variable "authorized_networks" {
  description = "CIDR ranges allowed to reach the control plane."
  type        = list(string)
  default     = []
}

variable "node_count" {
  description = "Nodes in the managed node pool (per zone for regional clusters)."
  type        = number
  default     = 1
}

variable "machine_type" {
  description = "Node machine type."
  type        = string
  default     = "e2-standard-2"
}

variable "kms_key_name" {
  description = "Optional CMEK crypto key for Kubernetes secrets and node boot disks (module kms-key output key_name)."
  type        = string
  default     = null
}

variable "deletion_protection" {
  description = "Protect the cluster from deletion. Default true (safe by default); set false explicitly for disposable dev clusters."
  type        = bool
  default     = true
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

variable "preload_images" {
  description = "Emulator only: locally built image references to load into the k3s node (the GCP emulator has no registry). Leave empty on real GKE."
  type        = list(string)
  default     = []
}

variable "binary_authorization" {
  description = "Binary Authorization evaluation mode: PROJECT_SINGLETON_POLICY_ENFORCE (default; the project's default policy allows all images until you restrict it) or DISABLED (when the Binary Authorization API is not enabled)."
  type        = string
  default     = "PROJECT_SINGLETON_POLICY_ENFORCE"
  validation {
    condition     = contains(["PROJECT_SINGLETON_POLICY_ENFORCE", "DISABLED"], var.binary_authorization)
    error_message = "binary_authorization must be PROJECT_SINGLETON_POLICY_ENFORCE or DISABLED."
  }
}

variable "intranode_visibility" {
  description = "Send pod-to-pod traffic on the same node through the VPC, so VPC flow logs and firewall rules see it."
  type        = bool
  default     = true
}
