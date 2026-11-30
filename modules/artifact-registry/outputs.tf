output "repository_url" {
  description = "Docker registry path, for example asia-south1-docker.pkg.dev/project/repo."
  value       = "${google_artifact_registry_repository.this.location}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.this.repository_id}"
}
