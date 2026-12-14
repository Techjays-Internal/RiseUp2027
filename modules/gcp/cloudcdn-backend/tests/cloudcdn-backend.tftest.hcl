# Plan-only test. Support level: PLAN ONLY (floci-gcp has no API for this service). Validates inputs and the planned configuration.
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

# floci-gcp 0.14 returns 501 "not implemented" for backendBuckets, sslCertificates and
# sslPolicies, so the CDN itself is checked at plan level. The origin bucket and key are real.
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
    name = "agp-cdn-kms-${run.setup.suffix}"
  }
}

run "origin_bucket" {
  module {
    source = "../gcs-bucket"
  }
  variables {
    name          = "agp-cdn-origin-${run.setup.suffix}"
    kms_key_name  = run.kms.key_name
    force_destroy = true
  }
}

run "plan" {
  command = plan
  variables {
    name        = "agp-cdn-t1"
    bucket_name = run.origin_bucket.name
    domains     = ["static.example.test"]
  }
  assert {
    condition     = google_compute_backend_bucket.this.enable_cdn == true
    error_message = "CDN must be enabled on the backend bucket"
  }
  assert {
    condition     = google_compute_ssl_policy.this.min_tls_version == "TLS_1_2" && google_compute_ssl_policy.this.profile == "MODERN"
    error_message = "TLS policy must be MODERN with TLS 1.2 minimum"
  }
}
