output "key_ring_id" {
  description = "Key ring ID."
  value       = google_kms_key_ring.this.id
}

output "key_name" {
  description = "Crypto key resource name; pass to kms_key_name of the other modules."
  value       = google_kms_crypto_key.this.id
}
