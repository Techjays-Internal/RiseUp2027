# Zone: var.zone when set, else the zone configured on the google provider, else the first
# zone that is UP in the provider region.
data "google_client_config" "current" {}

data "google_compute_zones" "available" {
  count   = var.zone == null && data.google_client_config.current.zone == "" ? 1 : 0
  project = var.project
  region  = data.google_client_config.current.region
  status  = "UP"
}

locals {
  zone = coalesce(var.zone, data.google_client_config.current.zone, try(sort(data.google_compute_zones.available[0].names)[0], ""))
}
