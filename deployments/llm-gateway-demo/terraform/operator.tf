# Hand-maintained root input (infra-pilot regenerates main.tf, not this file).
# Who may reach the dev gateway's load balancer. There is deliberately no default: the plan fails
# until the operator supplies addresses at deploy time, and addresses are never committed.
#   export TF_VAR_operator_cidrs='["<your public IP>/32"]'
# infra-pilot runs Terraform with the caller's environment, so the variable reaches plan and apply.
variable "operator_cidrs" {
  description = "IPv4 CIDRs allowed to call the gateway's load balancer (operator and benchmark machines)."
  type        = list(string)
  nullable    = false
  validation {
    condition     = length(var.operator_cidrs) > 0 && alltrue([for c in var.operator_cidrs : can(cidrnetmask(c)) && c != "0.0.0.0/0"])
    error_message = "operator_cidrs must list at least one IPv4 CIDR and must not be 0.0.0.0/0 (this dev endpoint is not public)."
  }
}
