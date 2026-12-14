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

# floci-gcp runs a real k3s cluster in Docker for this module.
run "setup" {
  module {
    source = "../_testing/suffix"
  }
}

run "network" {
  module {
    source = "../vpc-network"
  }
  variables {
    name                   = "agp-gke-net"
    private_service_access = false
  }
}

run "kms" {
  module {
    source = "../kms-key"
  }
  variables {
    name = "agp-gke-kms-${run.setup.suffix}"
  }
}

run "apply" {
  command = apply
  variables {
    name         = "agp-gke-t1"
    network      = run.network.network_id
    subnet       = run.network.subnet_id
    kms_key_name = run.kms.key_name
    node_count   = 1
    # Explicit (the module default became true, OPS-04): the test applies and destroys.
    deletion_protection = false
  }
  assert {
    condition     = output.cluster_name == "agp-gke-t1"
    error_message = "cluster name is wrong"
  }
  assert {
    condition     = length(output.endpoint) > 0 && length(output.ca_certificate) > 0
    error_message = "endpoint or CA certificate missing"
  }
}
