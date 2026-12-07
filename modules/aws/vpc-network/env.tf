# Availability zones come from the provider's region unless the caller lists them (var.azs).
data "aws_availability_zones" "available" {
  count = var.azs == null ? 1 : 0
  state = "available"
}

locals {
  region_azs = sort(flatten(data.aws_availability_zones.available[*].names))
  azs        = var.azs != null ? var.azs : slice(local.region_azs, 0, min(var.az_count, length(local.region_azs)))

  # NAT gateways (and private route tables): one shared, or one per zone.
  nat_count = var.public_subnets ? (var.nat_gateway_per_az ? length(local.azs) : 1) : 0
}
