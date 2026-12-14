# Full-stack composition on GKE (floci-gcp runs a real k3s cluster): Postgres with pgvector and
# Redis as StatefulSets, a backend, and an nginx ingress (config from a ConfigMap template) as the
# public entry. Used to prove the gcp:kubernetes path end to end on the emulator.
terraform {
  required_providers {
    google  = { source = "hashicorp/google", version = "~> 7.36" }
    kubectl = { source = "alekc/kubectl", version = "~> 3.0" }
    random  = { source = "hashicorp/random", version = "~> 3.9" }
  }
}

provider "google" {
  project               = "p4-test"
  region                = "us-central1"
  user_project_override = false

  # floci-gcp local emulator endpoints (see docs/gcp-emulator.md)
  storage_custom_endpoint          = "http://localhost:4588/storage/v1/"
  iam_custom_endpoint              = "http://localhost:4588/"
  iam_beta_custom_endpoint         = "http://localhost:4588/v1/"
  secret_manager_custom_endpoint   = "http://localhost:4588/v1/"
  cloud_run_v2_custom_endpoint     = "http://localhost:4588/v2/"
  sql_custom_endpoint              = "http://localhost:4588/sql/v1beta4/"
  kms_custom_endpoint              = "http://localhost:4588/v1/"
  pubsub_custom_endpoint           = "http://localhost:4588/v1/"
  compute_custom_endpoint          = "http://localhost:4588/compute/v1/"
  container_custom_endpoint        = "http://container.localhost:4588/"
  cloudfunctions2_custom_endpoint  = "http://localhost:4588/v2/"
  logging_custom_endpoint          = "http://localhost:4588/v2/"
  monitoring_custom_endpoint       = "http://localhost:4588/"
  service_usage_custom_endpoint    = "http://localhost:4588/v1/"
  resource_manager_custom_endpoint = "http://localhost:4588/v1/"
  cloud_billing_custom_endpoint    = "http://localhost:4588/v1/"
}

variable "name" {
  type    = string
  default = "p4-app"
}

variable "ingress_image" {
  description = "Locally built image to preload into k3s (proves the no-registry image path)."
  type        = string
  default     = "infra-pilot/p4/ingress:test"
}

module "cluster" {
  source         = "../../gke-cluster"
  name           = var.name
  project        = "p4-test"
  network        = "default"
  subnet         = "default"
  preload_images = [var.ingress_image]
  # Explicit example value (the module default became true, OPS-04): the example is disposable.
  deletion_protection = false
}

locals {
  kubernetes = module.cluster.kubernetes
  ns         = "default"
  # nginx resolves upstreams lazily through the cluster DNS: the official image fills
  # NGINX_LOCAL_RESOLVERS from /etc/resolv.conf when NGINX_ENTRYPOINT_LOCAL_RESOLVERS is set.
  ingress_conf = <<-EOT
    server {
      listen 8080;
      resolver $${NGINX_LOCAL_RESOLVERS} valid=10s;
      location /api/ {
        set $backend backend.${local.ns}.svc.cluster.local;
        proxy_pass http://$backend:5678;
      }
      location = /healthz { return 200 "ok\n"; }
      location / { return 200 "frontend placeholder\n"; }
    }
  EOT
}

provider "kubectl" {
  host                   = local.kubernetes.host
  cluster_ca_certificate = local.kubernetes.cluster_ca_certificate
  token                  = local.kubernetes.token
  load_config_file       = false
}

resource "random_password" "postgres" {
  length  = 32
  special = false
}

module "postgres" {
  source        = "../../gke-workload"
  name          = "postgres"
  image         = "pgvector/pgvector:pg16"
  port          = 5432
  stateful      = true
  data_path     = "/var/lib/postgresql/data"
  fs_group      = 999
  cpu           = "250m"
  memory        = "512Mi"
  environment   = { POSTGRES_DB = "app", POSTGRES_USER = "app", PGDATA = "/var/lib/postgresql/data/pgdata" }
  secret_values = { POSTGRES_PASSWORD = random_password.postgres.result }
}

module "redis" {
  source    = "../../gke-workload"
  name      = "redis"
  image     = "redis:7-alpine"
  port      = 6379
  stateful  = true
  data_path = "/data"
  fs_group  = 999
  cpu       = "100m"
  memory    = "128Mi"
}

module "backend" {
  source = "../../gke-workload"
  name   = "backend"
  image  = "hashicorp/http-echo:1.0"
  args   = ["-text=hello from backend", "-listen=:5678"]
  port   = 5678
  cpu    = "50m"
  memory = "64Mi"
}

module "ingress" {
  source       = "../../gke-workload"
  name         = "ingress"
  image        = var.ingress_image
  port         = 8080
  health_path  = "/healthz"
  cpu          = "100m"
  memory       = "128Mi"
  environment  = { NGINX_ENTRYPOINT_LOCAL_RESOLVERS = "1" }
  config_files = { "/etc/nginx/templates/default.conf.template" = local.ingress_conf }
}

output "kubeconfig" {
  value     = module.cluster.kubeconfig
  sensitive = true
}
