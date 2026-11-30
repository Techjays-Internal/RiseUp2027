output "oidc_provider_arn" {
  description = "The account's GitHub OIDC provider."
  value       = local.oidc_provider
}

output "plan_role_arn" {
  description = "Read-only role for terraform plan."
  value       = aws_iam_role.plan.arn
}

output "apply_role_arns" {
  description = "Apply role per environment."
  value       = { for env, role in aws_iam_role.apply : env => role.arn }
}

output "permissions_boundary_arn" {
  description = "Boundary every pipeline-created role must carry. Pass it to the environment roots."
  value       = aws_iam_policy.boundary.arn
}
