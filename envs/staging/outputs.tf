output "instance_id" {
  description = "The staging host."
  value       = module.compute.instance_id
}

output "server_hostname" {
  description = "SERVER_HOSTNAME written to the host's server.env."
  value       = module.compute.hostname
}

output "mission_control_url" {
  description = "Mission Control, once BOS is deployed onto the host."
  value       = module.compute.mission_control_url
}

output "ssm_session_command" {
  description = "Shell on the host through Session Manager."
  value       = module.compute.ssm_session_command
}

output "ssm_prefix" {
  description = "Where the host's settings live in Parameter Store."
  value       = module.secrets.parameter_prefix
}

output "parameter_names" {
  description = "Parameters created (names only)."
  value       = module.secrets.parameter_names
}

output "alerts_topic_arn" {
  description = "Alarm and budget topic."
  value       = module.monitoring.alerts_topic_arn
}

output "deploy_role_arn" {
  description = "Role a GitHub workflow assumes to deploy BOS onto this host, or null."
  value       = try(module.ops_access[0].role_arn, null)
}

output "data_volume_id" {
  description = "The Docker data volume (survives a host rebuild)."
  value       = module.storage.volume_id
}

output "app_document" {
  description = "SSM document for make app-preflight-<env> / app-deploy-<env>."
  value       = module.app.document_name
}

output "artifacts_bucket" {
  description = "Where scripts/release.py uploads BOS release bundles."
  value       = module.artifacts.bucket_name
}

output "image_build_project" {
  description = "CodeBuild project scripts/app.sh starts to build a release's images."
  value       = module.image_build.project_name
}

output "image_repository_prefix" {
  description = "ECR repositories are <prefix>/<image>; images are tagged with the release id."
  value       = module.registry.repository_prefix
}

output "images" {
  description = "The BOS images in the registry."
  value       = module.registry.images
}
