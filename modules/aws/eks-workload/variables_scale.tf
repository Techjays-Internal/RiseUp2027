# Scaling inputs. Every default keeps the module's earlier behaviour: a fixed replica count, no
# HorizontalPodAutoscaler, no PodDisruptionBudget, default scheduling.

variable "hpa_max_replicas" {
  description = "Maximum replicas. Setting it creates a HorizontalPodAutoscaler (autoscaling/v2) for a Deployment and leaves the replica count to it; null (default) = fixed replicas. Needs metrics-server in the cluster (eks-cluster metrics_server = true). Ignored for StatefulSets."
  type        = number
  default     = null
  validation {
    condition     = var.hpa_max_replicas == null || try(var.hpa_max_replicas >= 1, false)
    error_message = "hpa_max_replicas must be at least 1."
  }
}

variable "hpa_min_replicas" {
  description = "Minimum replicas of the HorizontalPodAutoscaler (null = replicas)."
  type        = number
  default     = null
}

variable "hpa_cpu_target" {
  description = "Target average CPU utilisation in percent of cpu_request (null = no CPU metric)."
  type        = number
  default     = 70
}

variable "hpa_memory_target" {
  description = "Target average memory utilisation in percent of memory_request (null = no memory metric)."
  type        = number
  default     = null
}

variable "pdb_min_available" {
  description = "Create a PodDisruptionBudget keeping at least this many pods during node drains and upgrades (null = none)."
  type        = number
  default     = null
}

variable "spread_across_zones" {
  description = "Spread pods across availability zones (topologySpreadConstraints on topology.kubernetes.io/zone, ScheduleAnyway)."
  type        = bool
  default     = false
}
