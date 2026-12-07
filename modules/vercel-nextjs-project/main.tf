resource "vercel_project" "this" {
  name            = var.name
  team_id         = var.team_id
  framework       = "nextjs"
  node_version    = var.node_version
  install_command = var.install_command
  build_command   = var.build_command
  root_directory  = var.root_directory

  # Functions run next to the database; a cross-region hop adds latency to every query.
  resource_config = {
    function_default_regions = var.function_regions
  }

  git_repository = var.git_repository == null ? null : {
    type              = var.git_repository.type
    repo              = var.git_repository.repo
    production_branch = var.git_repository.production_branch
  }
}

locals {
  plain = [for k, v in var.env : {
    key       = k
    value     = v
    target    = var.targets
    sensitive = false
  }]

  # Sensitive variables can't be read back in the dashboard and Vercel doesn't allow
  # them in the "development" target.
  secret = [for k in nonsensitive(keys(var.secret_env)) : {
    key       = k
    value     = var.secret_env[k]
    target    = setsubtract(var.targets, ["development"])
    sensitive = true
  }]
}

resource "vercel_project_environment_variables" "this" {
  project_id = vercel_project.this.id
  team_id    = var.team_id
  variables  = concat(local.plain, local.secret)
}
