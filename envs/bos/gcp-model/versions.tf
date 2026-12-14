terraform {
  required_version = ">= 1.11.0"

  # Local state on the lead's laptop (git-ignored), like bootstrap-aws: a show-and-tell
  # deployment in a sandbox project. Move to a GCS backend before anyone else applies it.

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "7.46.2"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}
