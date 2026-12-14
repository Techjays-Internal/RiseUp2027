variable "organization_id" {
  description = "Supabase organization slug the project belongs to."
  type        = string
}

variable "name" {
  description = "Project name, for example irona-dev."
  type        = string
}

variable "region" {
  description = "Supabase region. Keep it next to the app's compute: Vercel syd1 pairs with ap-southeast-2."
  type        = string
}

variable "instance_size" {
  description = "Compute size: micro, small, medium, large, xlarge and up. Anything above micro is billed per hour."
  type        = string
  default     = "micro"
}

variable "site_url" {
  description = "App URL Supabase Auth redirects to after sign-in."
  type        = string
}

variable "redirect_urls" {
  description = "Extra allowed redirect URLs, for example preview deployments."
  type        = list(string)
  default     = []
}

variable "disable_email_signup" {
  description = "Turn off email/password sign-up when the app only allows SSO."
  type        = bool
  default     = true
}

variable "google_oauth" {
  description = "Google sign-in client. Null leaves Google sign-in off."
  type = object({
    client_id = string
    secret    = string
  })
  default   = null
  sensitive = true
}

variable "azure_oauth" {
  description = "Microsoft (Azure) sign-in client. Null leaves it off."
  type = object({
    client_id  = string
    secret     = string
    tenant_url = optional(string, "https://login.microsoftonline.com/common")
  })
  default   = null
  sensitive = true
}
