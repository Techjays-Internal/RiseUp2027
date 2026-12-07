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

run "setup" {
  module {
    source = "../_testing/suffix"
  }
}

run "kms" {
  module {
    source = "../kms-key"
  }
  variables {
    name = "agp-run-kms-${run.setup.suffix}"
  }
}

run "apply" {
  command = apply
  variables {
    name                = "agp-run-t1"
    image               = "nginx:1.29-alpine"
    port                = 80
    health_path         = "/"
    environment         = { GREETING = "hello" }
    kms_key_name        = run.kms.key_name
    deletion_protection = false
  }
  assert {
    condition     = startswith(output.uri, "http")
    error_message = "service URI missing"
  }
  assert {
    condition     = output.name == "agp-run-t1"
    error_message = "service name is wrong"
  }
}
