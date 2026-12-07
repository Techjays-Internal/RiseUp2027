output "project_ref" {
  description = "Supabase project ref, used by the CLI (supabase link --project-ref)."
  value       = supabase_project.this.id
}

output "url" {
  description = "Project API URL, the app's NEXT_PUBLIC_SUPABASE_URL."
  value       = "https://${supabase_project.this.id}.supabase.co"
}

output "anon_key" {
  description = "Public anon key, the app's NEXT_PUBLIC_SUPABASE_ANON_KEY. Safe in the browser; RLS protects data."
  value       = data.supabase_apikeys.this.anon_key
  sensitive   = true
}

output "service_role_key" {
  description = "Service role key. Bypasses RLS: server jobs only, never a user-facing request."
  value       = data.supabase_apikeys.this.service_role_key
  sensitive   = true
}
