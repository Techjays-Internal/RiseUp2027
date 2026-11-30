variable "name" {
  description = "Cluster name."
  type        = string
}

variable "location" {
  description = "Region (regional cluster) or zone (zonal cluster)."
  type        = string
  default     = "us-central1"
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
  description = "Protect the cluster from deletion (production)."
  type        = bool
  default     = false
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
