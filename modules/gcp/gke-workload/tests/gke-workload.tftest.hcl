# Integration test against floci-gcp. Support level: REAL (the emulator runs this workload in Docker). Apply, assert, destroy.
provider "google" {
  project               = "agp-test"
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

# The kubectl provider is configured from the cluster created in the "cluster" run.
# floci-gcp's k3s accepts any non-empty bearer token (see docs/gcp-emulator.md).
provider "kubectl" {
  host                   = "https://${run.cluster.endpoint}"
  token                  = "fake"
  cluster_ca_certificate = base64decode(run.cluster.ca_certificate)
  load_config_file       = false
}

run "network" {
  module {
    source = "../vpc-network"
  }
  variables {
    name                   = "agp-gkw-net"
    private_service_access = false
  }
}

run "cluster" {
  module {
    source = "../gke-cluster"
  }
  variables {
    name       = "agp-gkw-cluster"
    network    = run.network.network_id
    subnet     = run.network.subnet_id
    node_count = 1
    # Explicit (the gke-cluster default became true, OPS-04): the test applies and destroys.
    deletion_protection = false
  }
}

run "apply" {
  command = apply
  variables {
    name                      = "agp-gkw-web"
    image                     = "nginx:1.29-alpine"
    port                      = 80
    health_path               = "/"
    read_only_root_filesystem = false
    run_as_non_root           = false
    wait_for_rollout          = true
  }
  assert {
    condition     = output.service_name == "agp-gkw-web"
    error_message = "service name is wrong"
  }
}
