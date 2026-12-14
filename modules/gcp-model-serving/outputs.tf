output "url" {
  description = "Service URL (callers need roles/run.invoker; locally: gcloud run services proxy)."
  value       = google_cloud_run_v2_service.this.uri
}

output "name" {
  description = "Service name."
  value       = google_cloud_run_v2_service.this.name
}
