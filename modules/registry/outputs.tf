output "registry" {
  description = "The registry host (<account>.dkr.ecr.<region>.amazonaws.com), for docker login."
  value       = split("/", values(aws_ecr_repository.this)[0].repository_url)[0]
}

output "repository_prefix" {
  description = "Repositories are <repository_prefix>/<image>."
  value       = var.name
}

output "images" {
  description = "The image names, one repository each."
  value       = var.images
}

output "repository_arns" {
  description = "ARNs of the repositories, by image."
  value       = { for k, r in aws_ecr_repository.this : k => r.arn }
}

output "pull_policy_json" {
  description = "IAM policy that pulls these images and nothing else. Attach it to the host role."
  value       = data.aws_iam_policy_document.pull.json
}

output "push_policy_json" {
  description = "IAM policy that pushes to these repositories and nothing else. For modules/image-build."
  value       = data.aws_iam_policy_document.push.json
}
