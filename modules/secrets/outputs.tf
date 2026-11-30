output "parameter_prefix" {
  description = "The SSM prefix. Goes into the host's server.env as BOS_SSM_PREFIX."
  value       = var.parameter_prefix
}

output "parameter_names" {
  description = "Every parameter this module manages (names only, never values)."
  value = sort(concat(
    [for p in aws_ssm_parameter.generated : p.name],
    [for p in aws_ssm_parameter.fernet : p.name],
    [for p in aws_ssm_parameter.placeholder : p.name],
    [for p in aws_ssm_parameter.setting : p.name],
  ))
}

output "read_policy_json" {
  description = "IAM policy that reads this prefix and decrypts its key through SSM only. Attach it to the host role."
  value       = data.aws_iam_policy_document.read.json
}
