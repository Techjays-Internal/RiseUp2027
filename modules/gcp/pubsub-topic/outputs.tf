output "topic_id" {
  description = "Topic ID."
  value       = google_pubsub_topic.this.id
}

output "subscription_id" {
  description = "Subscription ID."
  value       = google_pubsub_subscription.this.id
}

output "dead_letter_topic_id" {
  description = "Dead-letter topic ID."
  value       = google_pubsub_topic.dead_letter.id
}
