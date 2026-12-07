# Vertex AI endpoint with CMEK and optional private (VPC-peered) access. Models are deployed to
# it by the ML pipeline (gcloud ai endpoints deploy-model), not by Terraform.
resource "random_integer" "endpoint_id" {
  min = 100000000
  max = 999999999
}

resource "google_vertex_ai_endpoint" "this" {
  name         = tostring(random_integer.endpoint_id.result)
  display_name = var.name
  project      = var.project
  location     = local.region
  network      = var.network
  labels       = var.labels

  dynamic "encryption_spec" {
    for_each = var.kms_key_name == null ? [] : [var.kms_key_name]
    content {
      kms_key_name = encryption_spec.value
    }
  }
}
