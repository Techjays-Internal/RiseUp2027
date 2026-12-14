# Integration test against the local GCP emulator (floci-gcp): apply, assert, destroy.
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

run "apply" {
  command = apply
  variables {
    name                   = "agp-net-t1"
    private_service_access = false
  }
  assert {
    condition     = output.subnet_name == "agp-net-t1-private"
    error_message = "subnet name is wrong"
  }
}
