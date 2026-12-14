# Region: var.location when set, otherwise the region configured on the google provider.
# (data.google_client_config.current is declared in main.tf)
locals {
  location = coalesce(var.location, data.google_client_config.current.region)
}
