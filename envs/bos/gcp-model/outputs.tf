output "url" {
  description = "Service URL (private: use `gcloud run services proxy bos-model` or an identity token)."
  value       = try(module.serving[0].url, null)
}

output "bucket" {
  description = "Model bucket (the release script uploads the manifest's files here)."
  value       = module.models_bucket.name
}

output "registry" {
  description = "Artifact Registry repository for the gateway and the mirrored llama.cpp image."
  value       = module.registry.repository_url
}
