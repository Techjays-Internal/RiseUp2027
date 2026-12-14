variable "name" {
  description = "Workload name (Deployment and Service)."
  type        = string
}

variable "namespace" {
  description = "Namespace."
  type        = string
  default     = "default"
}

variable "image" {
  description = "Container image."
  type        = string
}

variable "args" {
  description = "Optional container arguments."
  type        = list(string)
  default     = []
}

variable "port" {
  description = "Container and service port; null for workers without a Service."
  type        = number
  default     = null
}

variable "command" {
  description = "Optional container command (entrypoint override)."
  type        = list(string)
  default     = []
}

variable "secret_values" {
  description = "Secret environment variables created by this module: env name => value (stored in a Kubernetes Secret, injected with secretKeyRef)."
  type        = map(string)
  default     = {}
  sensitive   = true
}

variable "config_files" {
  description = "Files to mount read-only: absolute path in the container => content (ConfigMap), e.g. an nginx config."
  type        = map(string)
  default     = {}
}

variable "writable_paths" {
  description = "Directories backed by emptyDir, for images that write caches/pid files while the root filesystem is read-only."
  type        = list(string)
  default     = []
}

variable "tcp_probe" {
  description = "Use a TCP readiness probe on the port when health_path is null (non-HTTP services)."
  type        = bool
  default     = false
}

variable "stateful" {
  description = "Run as a StatefulSet with a persistent volume (databases, caches)."
  type        = bool
  default     = false
}

variable "data_path" {
  description = "Mount path of the persistent volume when stateful (e.g. /var/lib/postgresql/data, /data)."
  type        = string
  default     = "/data"
}

variable "storage_size" {
  description = "Persistent volume size when stateful."
  type        = string
  default     = "1Gi"
}

variable "fs_group" {
  description = "Pod fsGroup so the volume is writable by the container user (e.g. 999 for postgres/redis)."
  type        = number
  default     = null
}

variable "image_pull_policy" {
  description = "IfNotPresent works for images preloaded into the emulator's k3s node."
  type        = string
  default     = "IfNotPresent"
}

variable "replicas" {
  description = "Replicas."
  type        = number
  default     = 1
}

variable "cpu" {
  description = "CPU request and limit."
  type        = string
  default     = "250m"
}

variable "cpu_request" {
  description = "CPU reserved for scheduling (requests). Small by default so several services fit on one node; var.cpu is the limit."
  type        = string
  default     = "50m"
}

variable "memory_request" {
  description = "Memory reserved for scheduling (requests). Small by default so several services fit on one node; var.memory is the limit."
  type        = string
  default     = "128Mi"
}

variable "memory" {
  description = "Memory request and limit."
  type        = string
  default     = "256Mi"
}

variable "environment" {
  description = "Plain, NON-SECRET environment variables."
  type        = map(string)
  default     = {}
}

variable "secret_env" {
  description = "Secret environment variables: env name => { secret = Kubernetes Secret name, key = key in it }."
  type        = map(object({ secret = string, key = string }))
  default     = {}
}

variable "health_path" {
  description = "HTTP readiness/liveness path; null disables probes."
  type        = string
  default     = null
}

variable "service_type" {
  description = "ClusterIP (default) or LoadBalancer."
  type        = string
  default     = "ClusterIP"
}

variable "read_only_root_filesystem" {
  description = "Mount the root filesystem read-only. Many off-the-shelf images need write access, so the default is false."
  type        = bool
  default     = false
}

variable "run_as_non_root" {
  description = "Require a non-root user. Off by default because many public images run as root."
  type        = bool
  default     = false
}

variable "wait_for_rollout" {
  description = "Wait until the Deployment is available."
  type        = bool
  default     = true
}

variable "labels" {
  description = "Labels applied to the Deployment, pods and Service."
  type        = map(string)
  default     = {}
}
