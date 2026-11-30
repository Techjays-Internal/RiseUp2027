variable "parameter_prefix" {
  description = "SSM path that holds this environment's settings, for example \"/bos-dev\". The host's env-from-ssm.py reads everything under it."
  type        = string

  validation {
    condition     = can(regex("^/[a-z0-9][a-z0-9-]{2,40}$", var.parameter_prefix))
    error_message = "The parameter_prefix must look like /bos-dev: a slash, then lowercase letters, digits or hyphens."
  }

  # The BOS production and dev servers' prefixes. A sandbox must never write there, even in a sandbox account.
  validation {
    condition     = !contains(["/salesops-v15", "/salesops-dev"], var.parameter_prefix)
    error_message = "That prefix belongs to the real BOS servers. Use your own, for example /bos-dev."
  }
}

variable "account_id" {
  description = "AWS account of the parameters, used to build the read policy's ARNs. Passed in, never hard-coded."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "The account_id must be 12 digits."
  }
}

variable "kms_key_arn" {
  description = "KMS key that encrypts the SecureStrings."
  type        = string
}

variable "generated_secrets" {
  description = "SecureStrings Terraform generates (letters and digits only: they end up inside Postgres URLs). Write-only: never in state."
  type        = list(string)
  default = [
    "POSTGRES_PASSWORD",
    "MEMORY_DB_PASSWORD",
    "SALESOPS_DB_PASSWORD",
    "BRAIN_DB_PASSWORD",
    "BRAIN_SERVER_TOKEN",
    "CONNECTOR_TOKEN",
    "SALESOPS_SESSION_SECRET",
    "BOSM_SESSION_SECRET",
  ]
}

variable "fernet_secrets" {
  description = "SecureStrings that must be a Fernet key (32 bytes, URL-safe base64), for example PERSON_TOKEN_ENCRYPTION_KEY."
  type        = list(string)
  default     = ["PERSON_TOKEN_ENCRYPTION_KEY"]
}

variable "placeholder_secrets" {
  description = "SecureStrings someone else fills later (seed mints the Memory tokens). Created as \"unset\", the placeholder env-from-ssm.py understands; Terraform never overwrites them."
  type        = list(string)
  default = [
    "MEMORY_TOKEN",
    "MEMORY_OPS_TOKEN",
    # No Google sign-in in the bootcamp (BOOTCAMP.md): these stay "unset".
    "GOOGLE_OAUTH_CLIENT_ID",
    "GOOGLE_OAUTH_CLIENT_SECRET",
  ]
}

variable "settings" {
  description = "Plain (String) parameters. BRAIN_MODEL=fake keeps the Brain on the fake model: no model key in the sandbox."
  type        = map(string)
  default = {
    BRAIN_MODEL = "fake"
  }

  validation {
    condition     = try(contains(["fake", "gemini_api", "vertex"], var.settings["BRAIN_MODEL"]), true)
    error_message = "BRAIN_MODEL is fake, gemini_api or vertex (env-from-ssm.py refuses anything else)."
  }
}

variable "secret_version" {
  description = "Bump to regenerate every generated secret (rotation). The values themselves never enter state."
  type        = number
  default     = 1
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
