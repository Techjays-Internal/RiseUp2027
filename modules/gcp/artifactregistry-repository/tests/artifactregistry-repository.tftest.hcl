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

# floci-gcp 0.14 has no Artifact Registry API: the repository is verified at plan level only.
run "plan" {
  command = plan
  variables {
    name         = "agp-ar-t1"
    kms_key_name = "projects/agp-test/locations/us-central1/keyRings/agp-ar/cryptoKeys/agp-ar-key"
  }
  assert {
    condition     = google_artifact_registry_repository.this.format == "DOCKER"
    error_message = "repository must be a Docker repository"
  }
  assert {
    condition     = google_artifact_registry_repository.this.docker_config[0].immutable_tags == true
    error_message = "tags must be immutable"
  }
  assert {
    condition     = google_artifact_registry_repository.this.kms_key_name != null
    error_message = "repository must be encrypted with the customer-managed key"
  }
}
