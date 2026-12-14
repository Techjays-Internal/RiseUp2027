# Kubernetes workload + Service with hardened pod defaults (no privilege, no privilege escalation,
# RuntimeDefault seccomp, no service-account token automount). Runs as a Deployment, or as a
# StatefulSet with a persistent volume when `stateful = true` (databases, caches).
#
# Objects are applied as manifests with the alekc/kubectl provider (configured by the caller from
# module eks-cluster output `kubernetes`). The hashicorp/kubernetes provider (2.38 and 3.6) was
# found to spin forever formatting a debug log line before sending any request (see README).
locals {
  labels   = merge(var.labels, { "app.kubernetes.io/name" = var.name, "app.kubernetes.io/managed-by" = "infra-pilot" })
  selector = { "app.kubernetes.io/name" = var.name }

  # Config files: absolute path => content. ConfigMap keys must be simple names.
  config_keys = { for p, _ in var.config_files : p => replace(trimprefix(p, "/"), "/", "__") }
  has_files   = length(var.config_files) > 0
  has_secrets = length(var.secret_values) > 0
  kind        = var.stateful ? "StatefulSet" : "Deployment"

  env = concat(
    [for k, v in var.environment : { name = k, value = v }],
    [for k, v in var.secret_env : { name = k, valueFrom = { secretKeyRef = { name = v.secret, key = v.key } } }],
    [for k in nonsensitive(sort(keys(var.secret_values))) : { name = k, valueFrom = { secretKeyRef = { name = "${var.name}-env", key = k } } }],
  )

  # jsondecode gives every branch the same (dynamic) type.
  probe = jsondecode(
    var.port == null ? "null" :
    var.health_path != null ? jsonencode({ httpGet = { path = var.health_path, port = var.port }, periodSeconds = 10 }) :
    (var.tcp_probe || var.stateful) ? jsonencode({ tcpSocket = { port = var.port }, periodSeconds = 10 }) : "null"
  )

  volume_mounts = concat(
    [for p, _ in var.config_files : { name = "files", mountPath = p, subPath = local.config_keys[p], readOnly = true }],
    [for p in var.writable_paths : { name = "scratch-${substr(sha1(p), 0, 8)}", mountPath = p }],
    var.stateful ? [{ name = "data", mountPath = var.data_path, subPath = "data" }] : [],
  )

  volumes = concat(
    local.has_files ? [{ name = "files", configMap = { name = "${var.name}-files" } }] : [],
    [for p in var.writable_paths : { name = "scratch-${substr(sha1(p), 0, 8)}", emptyDir = {} }],
  )

  container = { for k, v in {
    name            = var.name
    image           = var.image
    imagePullPolicy = var.image_pull_policy
    command         = length(var.command) > 0 ? var.command : null
    args            = length(var.args) > 0 ? var.args : null
    ports           = var.port == null ? null : [{ containerPort = var.port }]
    env             = length(local.env) > 0 ? local.env : null
    resources       = { requests = { cpu = var.cpu_request, memory = var.memory_request }, limits = { cpu = var.cpu, memory = var.memory } }
    securityContext = {
      privileged               = false
      allowPrivilegeEscalation = false
      readOnlyRootFilesystem   = var.stateful ? false : var.read_only_root_filesystem
      runAsNonRoot             = var.run_as_non_root
    }
    readinessProbe = local.probe
    volumeMounts   = length(local.volume_mounts) > 0 ? local.volume_mounts : null
  } : k => v if v != null }

  pod_spec = { for k, v in {
    automountServiceAccountToken = false
    securityContext              = { for sk, sv in { seccompProfile = { type = "RuntimeDefault" }, fsGroup = var.fs_group } : sk => sv if sv != null }
    containers                   = [local.container]
    topologySpreadConstraints    = local.spread
    volumes                      = length(local.volumes) > 0 ? local.volumes : null
  } : k => v if v != null }

  workload_spec = merge(
    {
      selector = { matchLabels = local.selector }
      template = {
        metadata = { labels = local.labels, annotations = { "infra-pilot/config-hash" = sha1(jsonencode(var.config_files)) } }
        spec     = local.pod_spec
      }
    },
    # With a HorizontalPodAutoscaler (scale.tf) the replica count is left to it.
    jsondecode(local.hpa ? "{}" : jsonencode({ replicas = var.stateful ? 1 : var.replicas })),
    # jsondecode keeps both branches the same (dynamic) type for the conditional.
    jsondecode(var.stateful ? jsonencode({
      serviceName = var.name
      volumeClaimTemplates = [{
        metadata = { name = "data" }
        spec     = { accessModes = ["ReadWriteOnce"], resources = { requests = { storage = var.storage_size } } }
      }]
    }) : "{}")
  )
}

resource "kubectl_manifest" "files" {
  count = local.has_files ? 1 : 0
  yaml_body = yamlencode({
    apiVersion = "v1"
    kind       = "ConfigMap"
    metadata   = { name = "${var.name}-files", namespace = var.namespace, labels = local.labels }
    data       = { for p, c in var.config_files : local.config_keys[p] => c }
  })
}

resource "kubectl_manifest" "secret" {
  count = local.has_secrets ? 1 : 0
  yaml_body = yamlencode({
    apiVersion = "v1"
    kind       = "Secret"
    type       = "Opaque"
    metadata   = { name = "${var.name}-env", namespace = var.namespace, labels = local.labels }
    stringData = var.secret_values
  })
  sensitive_fields = ["stringData"]
}

resource "kubectl_manifest" "workload" {
  yaml_body = yamlencode({
    apiVersion = "apps/v1"
    kind       = local.kind
    metadata   = { name = var.name, namespace = var.namespace, labels = local.labels }
    spec       = local.workload_spec
  })
  wait_for_rollout = var.wait_for_rollout
  depends_on       = [kubectl_manifest.files, kubectl_manifest.secret]
}

resource "kubectl_manifest" "service" {
  count = var.port == null ? 0 : 1
  yaml_body = yamlencode({
    apiVersion = "v1"
    kind       = "Service"
    metadata   = { name = var.name, namespace = var.namespace, labels = local.labels }
    spec = {
      type     = var.service_type
      selector = local.selector
      ports    = [{ port = var.port, targetPort = var.port }]
    }
  })
}
