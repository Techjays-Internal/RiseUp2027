# Test helper: performs one HTTP GET so assertions can inspect the response.
terraform {
  required_providers {
    http = { source = "hashicorp/http", version = ">= 3.4" }
  }
}

variable "url" {
  description = "URL to request."
  type        = string
}

data "http" "probe" {
  url = var.url
  retry {
    attempts     = 5
    min_delay_ms = 2000
  }
}
