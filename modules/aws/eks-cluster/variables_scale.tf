# Scaling inputs. Every default keeps the module's earlier behaviour: on-demand nodes, no
# cluster-autoscaler permissions, no metrics-server add-on.

variable "cluster_autoscaler" {
  description = "Create the IAM role (EKS Pod Identity, service account kube-system/cluster-autoscaler) that the Kubernetes Cluster Autoscaler needs to resize the managed node group between node_min_size and node_max_size. The autoscaler itself is installed separately. Set node_desired_size = node_min_size: Terraform resets the desired size on every apply."
  type        = bool
  default     = false
}

variable "metrics_server" {
  description = "Install the metrics-server EKS add-on (CPU/memory metrics for HorizontalPodAutoscalers, eks-workload hpa_max_replicas)."
  type        = bool
  default     = false
}

variable "node_capacity_type" {
  description = "ON_DEMAND or SPOT for the managed node group (null = provider default, ON_DEMAND)."
  type        = string
  default     = null
  validation {
    condition     = var.node_capacity_type == null || contains(["ON_DEMAND", "SPOT"], coalesce(var.node_capacity_type, "ON_DEMAND"))
    error_message = "node_capacity_type must be ON_DEMAND or SPOT."
  }
}
