terraform {
  backend "gcs" {}
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "7.46.2"
    }
    random = {
      source  = "hashicorp/random"
      version = "3.7.2"
    }
    vercel = {
      source  = "vercel/vercel"
      version = "5.29.0"
    }
    supabase = {
      source  = "supabase/supabase"
      version = "1.11.1"
    }
  }
}
