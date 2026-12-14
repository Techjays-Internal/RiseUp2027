output "ip_address" {
  description = "Global IP address of the CDN endpoint."
  value       = google_compute_global_address.this.address
}

output "backend_bucket_id" {
  description = "Backend bucket ID."
  value       = google_compute_backend_bucket.this.id
}

output "url_map_id" {
  description = "URL map ID."
  value       = google_compute_url_map.this.id
}
