terraform {
  required_version = ">= 1.11.0"
  required_providers {
    supabase = {
      source  = "supabase/supabase"
      version = ">= 1.11.0"
    }
    random = {
      source  = "hashicorp/random"
      version = ">= 3.7.0"
    }
  }
}
