output "schedule_names" {
  description = "The start and stop schedules."
  value       = [aws_scheduler_schedule.start.name, aws_scheduler_schedule.stop.name]
}

output "role_arn" {
  description = "The scheduler's role."
  value       = aws_iam_role.scheduler.arn
}
