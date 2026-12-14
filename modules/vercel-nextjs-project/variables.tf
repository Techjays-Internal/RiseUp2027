variable "name" {
  description = "Vercel project name, for example irona-dev."
  type        = string
}

variable "team_id" {
  description = "Vercel team ID or slug. Null uses the token's personal account."
  type        = string
  default     = null
}

variable "node_version" {
  description = "Node.js major version, for example 22.x. Match the app's CI."
  type        = string
  default     = "22.x"
}

variable "install_command" {
  description = "Install command. Match the app's package manager (pnpm install --frozen-lockfile)."
  type        = string
  default     = null
}

variable "build_command" {
  description = "Build command. Null uses the framework default (next build)."
  type        = string
  default     = null
}

variable "root_directory" {
  description = "App folder inside the repo, for monorepos. Null for the repo root."
  type        = string
  default     = null
}

variable "function_regions" {
  description = "Vercel function regions, for example [\"syd1\"]. Match the app's vercel.json and its database region."
  type        = set(string)
}

variable "git_repository" {
  description = "Connect a Git repo for push-to-deploy. Null to deploy only with the CLI."
  type = object({
    type              = string
    repo              = string
    production_branch = optional(string, "main")
  })
  default = null
}

variable "targets" {
  description = "Environments the variables apply to: production, preview, development."
  type        = set(string)
  default     = ["production", "preview"]
}

variable "env" {
  description = "Plain, non-secret environment variables (NEXT_PUBLIC_* and config)."
  type        = map(string)
  default     = {}
}

variable "secret_env" {
  description = "Secret environment variables, stored as sensitive in Vercel."
  type        = map(string)
  default     = {}
  sensitive   = true
}
