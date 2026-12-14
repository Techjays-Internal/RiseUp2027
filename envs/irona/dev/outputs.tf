output "vercel_project_id" {
  description = "Vercel project ID."
  value       = module.vercel.project_id
}

output "supabase_project_ref" {
  description = "Supabase project ref."
  value       = module.supabase.project_ref
}
