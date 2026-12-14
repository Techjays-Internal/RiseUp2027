output "project_id" {
  description = "Vercel project ID."
  value       = vercel_project.this.id
}

output "name" {
  description = "Vercel project name; the default URL is https://<name>.vercel.app."
  value       = vercel_project.this.name
}
