output "url" {
  description = "Mission Control, once BOS is deployed on the host."
  value       = module.host.url
}

output "instance_id" {
  description = "For SSM sessions: aws ssm start-session --target <id>."
  value       = module.host.instance_id
}

output "ssm_prefix" {
  description = "Settings prefix the host reads."
  value       = module.secrets.prefix
}

output "parameters_to_fill" {
  description = "Parameters a person or scripts/seed.sh must fill before the first deploy."
  value       = module.secrets.manual_names
}

output "deploy_role_arn" {
  description = "GitHub repo variable AWS_ROLE_ARN, or null without a deploy role."
  value       = try(module.deploy_role[0].role_arn, null)
}
