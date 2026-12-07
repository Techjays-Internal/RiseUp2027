output "id" {
  description = "Endpoint resource ID."
  value       = google_vertex_ai_endpoint.this.id
}

output "endpoint_name" {
  description = "Numeric endpoint name."
  value       = google_vertex_ai_endpoint.this.name
}
