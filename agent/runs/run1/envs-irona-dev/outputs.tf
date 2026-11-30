output "vercel_project_id" {
  description = "Vercel project ID."
  value       = module.vercel.project_id
}

output "vercel_url" {
  description = "Vercel project URL."
  value       = "https://${module.vercel.name}.vercel.app"
}

output "supabase_project_ref" {
  description = "Supabase project ref."
  value       = module.supabase.project_ref
}
