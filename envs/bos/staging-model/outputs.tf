output "instance_id" {
  description = "Serving host (scripts/aws/run-on-host.sh and tunnel.sh use it)."
  value       = module.host.instance_id
}

output "gateway_url" {
  description = "The gateway inside staging's VPC. BOS's Brain: GOOGLE_GEMINI_BASE_URL=<this>, model bos-finsent-ft."
  value       = "http://${module.host.private_ip}:8088"
}

output "dashboard_url" {
  description = "Cost and latency dashboard."
  value       = module.dashboard.dashboard_url
}

output "alarm_names" {
  description = "Latency, spend and error-rate alarms."
  value       = module.dashboard.alarm_names
}

output "ssm_prefix" {
  description = "Settings prefix of the serving host."
  value       = module.secrets.prefix
}

output "parameters_to_fill" {
  description = "Set these once by hand (aws ssm put-parameter --overwrite): the Gemini key for the hosted comparison."
  value       = module.secrets.manual_names
}
