# Region: var.region when set, otherwise the region configured on the google provider.
data "google_client_config" "current" {}

locals {
  region = coalesce(var.region, data.google_client_config.current.region)
}
