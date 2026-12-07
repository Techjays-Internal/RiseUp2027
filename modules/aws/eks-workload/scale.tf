# HorizontalPodAutoscaler and PodDisruptionBudget (both optional; Deployments only for the HPA).
locals {
  hpa = var.hpa_max_replicas != null && !var.stateful
  hpa_metrics = concat(
    var.hpa_cpu_target == null ? [] : [{ type = "Resource", resource = { name = "cpu", target = { type = "Utilization", averageUtilization = var.hpa_cpu_target } } }],
    var.hpa_memory_target == null ? [] : [{ type = "Resource", resource = { name = "memory", target = { type = "Utilization", averageUtilization = var.hpa_memory_target } } }],
  )
  spread = var.spread_across_zones ? [{
    maxSkew           = 1
    topologyKey       = "topology.kubernetes.io/zone"
    whenUnsatisfiable = "ScheduleAnyway"
    labelSelector     = { matchLabels = local.selector }
  }] : null
}

resource "kubectl_manifest" "hpa" {
  count = local.hpa ? 1 : 0
  yaml_body = yamlencode({
    apiVersion = "autoscaling/v2"
    kind       = "HorizontalPodAutoscaler"
    metadata   = { name = var.name, namespace = var.namespace, labels = local.labels }
    spec = {
      scaleTargetRef = { apiVersion = "apps/v1", kind = local.kind, name = var.name }
      minReplicas    = coalesce(var.hpa_min_replicas, var.replicas)
      maxReplicas    = var.hpa_max_replicas
      metrics        = local.hpa_metrics
    }
  })
  depends_on = [kubectl_manifest.workload]

  lifecycle {
    precondition {
      condition     = coalesce(var.hpa_min_replicas, var.replicas) <= coalesce(var.hpa_max_replicas, var.replicas) && length(local.hpa_metrics) > 0
      error_message = "hpa_min_replicas (or replicas) must not exceed hpa_max_replicas, and at least one of hpa_cpu_target / hpa_memory_target must be set."
    }
  }
}

resource "kubectl_manifest" "pdb" {
  count = var.pdb_min_available == null ? 0 : 1
  yaml_body = yamlencode({
    apiVersion = "policy/v1"
    kind       = "PodDisruptionBudget"
    metadata   = { name = var.name, namespace = var.namespace, labels = local.labels }
    spec       = { minAvailable = var.pdb_min_available, selector = { matchLabels = local.selector } }
  })
  depends_on = [kubectl_manifest.workload]
}
