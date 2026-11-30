output "vercel_project_id" {
  description = "Vercel project ID."
  value       = module.vercel.project_id
}

output "vercel_project_name" {
  description = "Vercel project name."
  value       = module.vercel.name
}

output "supabase_project_ref" {
  description = "Supabase project ref."
  value       = module.supabase.project_ref
}
