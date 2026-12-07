output "schedule_names" {
  description = "The start and stop schedules."
  value       = [for s in aws_scheduler_schedule.this : s.name]
}
