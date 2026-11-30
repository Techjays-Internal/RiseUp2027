output "project_name" {
  description = "The CodeBuild project scripts/app.sh starts with RELEASE=<release id>."
  value       = aws_codebuild_project.images.name
}

output "log_group_name" {
  description = "Build logs."
  value       = aws_cloudwatch_log_group.build.name
}
