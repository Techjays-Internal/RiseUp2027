# Test helper: a random suffix for names that cannot be reused after destroy.
# GCP KMS key rings and crypto keys are never deleted (on GCP and in the emulator),
# so every test run needs fresh names.
terraform {
  required_version = ">= 1.10"
  required_providers {
    random = { source = "hashicorp/random", version = ">= 3.6" }
  }
}

resource "random_id" "this" {
  byte_length = 3
}

output "suffix" {
  description = "Six hex characters, unique per test run."
  value       = random_id.this.hex
}
