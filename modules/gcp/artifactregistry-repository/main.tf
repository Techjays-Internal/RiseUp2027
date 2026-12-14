# Docker repository with immutable tags, CMEK and a cleanup policy.
resource "google_artifact_registry_repository" "this" {
  repository_id          = var.name
  project                = var.project
  location               = local.region
  format                 = "DOCKER"
  description            = "Container images for ${var.name}"
  kms_key_name           = var.kms_key_name
  labels                 = var.labels
  cleanup_policy_dry_run = false

  docker_config {
    immutable_tags = true
  }

  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = var.keep_versions
    }
  }
}
