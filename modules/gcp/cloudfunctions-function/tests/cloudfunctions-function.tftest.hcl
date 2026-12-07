# Integration test against floci-gcp. Support level: CONTROL PLANE (the API is emulated, nothing runs). Apply, assert, destroy.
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
    name = "agp-fn-kms-${run.setup.suffix}"
  }
}

run "source_bucket" {
  module {
    source = "../gcs-bucket"
  }
  variables {
    name          = "agp-fn-src-${run.setup.suffix}"
    kms_key_name  = run.kms.key_name
    force_destroy = true
  }
}

run "apply" {
  command = apply
  variables {
    name          = "agp-fn-t1"
    runtime       = "python313"
    entry_point   = "handler"
    source_bucket = run.source_bucket.name
    source_object = "function.zip"
    kms_key_name  = run.kms.key_name
  }
  assert {
    condition     = output.name == "agp-fn-t1"
    error_message = "function name is wrong"
  }
  assert {
    condition     = endswith(output.service_account_email, ".iam.gserviceaccount.com")
    error_message = "dedicated service account missing"
  }
}
