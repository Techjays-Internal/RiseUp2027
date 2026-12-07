output "prefix" {
  description = "The prefix the host's role may read."
  value       = var.prefix
}

output "manual_names" {
  description = "Full names a person must fill before the first deploy."
  value       = [for k in var.manual : "${var.prefix}/${k}"]
}
