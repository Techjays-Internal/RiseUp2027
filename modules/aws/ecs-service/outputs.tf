output "service_name" { value = aws_ecs_service.this.name }
output "task_definition_arn" { value = aws_ecs_task_definition.this.arn }
output "task_role_arn" { value = aws_iam_role.task.arn }
output "log_group" { value = aws_cloudwatch_log_group.this.name }
output "autoscaling_enabled" {
  description = "Whether Application Auto Scaling manages the task count (autoscaling_max_count set)."
  value       = local.autoscaling
}
output "security_group_id" {
  description = "The service's own security group (create_security_group = true), else null. Allow it as a source on the services this one calls."
  value       = one(aws_security_group.this[*].id)
}
