# Key ring and a symmetric crypto key with automatic rotation, used for CMEK by the other modules.
resource "google_kms_key_ring" "this" {
  name     = var.name
  location = local.location
  project  = var.project
}

resource "google_kms_crypto_key" "this" {
  name            = "${var.name}-key"
  key_ring        = google_kms_key_ring.this.id
  purpose         = "ENCRYPT_DECRYPT"
  rotation_period = var.rotation_period
  labels          = var.labels

  version_template {
    algorithm        = "GOOGLE_SYMMETRIC_ENCRYPTION"
    protection_level = var.protection_level
  }
}

# Service agents (e.g. Cloud SQL, Cloud Run, GCS) that encrypt with this key.
resource "google_kms_crypto_key_iam_member" "encrypters" {
  for_each      = toset(var.encrypter_members)
  crypto_key_id = google_kms_crypto_key.this.id
  role          = "roles/cloudkms.cryptoKeyEncrypterDecrypter"
  member        = each.value
}
