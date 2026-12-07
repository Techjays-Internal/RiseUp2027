output "id" {
  description = "Repository ID."
  value       = google_artifact_registry_repository.this.id
}

output "registry" {
  description = "Docker registry host/path for image references."
  value       = "${local.region}-docker.pkg.dev/${google_artifact_registry_repository.this.project}/${google_artifact_registry_repository.this.repository_id}"
}
