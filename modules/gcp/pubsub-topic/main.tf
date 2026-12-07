# Topic + subscription with a dead-letter topic, retry policy and CMEK.
resource "google_pubsub_topic" "this" {
  name                       = var.name
  project                    = var.project
  kms_key_name               = var.kms_key_name
  message_retention_duration = var.message_retention_duration
  labels                     = var.labels
}

resource "google_pubsub_topic" "dead_letter" {
  name                       = "${var.name}-dlq"
  project                    = var.project
  kms_key_name               = var.kms_key_name
  message_retention_duration = var.message_retention_duration
  labels                     = var.labels
}

resource "google_pubsub_subscription" "this" {
  name                       = "${var.name}-sub"
  project                    = var.project
  topic                      = google_pubsub_topic.this.id
  ack_deadline_seconds       = var.ack_deadline_seconds
  message_retention_duration = var.message_retention_duration
  labels                     = var.labels

  dead_letter_policy {
    dead_letter_topic     = google_pubsub_topic.dead_letter.id
    max_delivery_attempts = var.max_delivery_attempts
  }

  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }

  expiration_policy {
    ttl = ""
  }
}

# Keeps dead-lettered messages for inspection.
resource "google_pubsub_subscription" "dead_letter" {
  name                       = "${var.name}-dlq-sub"
  project                    = var.project
  topic                      = google_pubsub_topic.dead_letter.id
  message_retention_duration = var.message_retention_duration
  labels                     = var.labels

  expiration_policy {
    ttl = ""
  }
}
