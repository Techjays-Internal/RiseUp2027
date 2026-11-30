# Test fixture: requests a URL as a viewer would and exposes the response.
terraform {
  required_providers {
    http = { source = "hashicorp/http", version = ">= 3.4" }
  }
}

variable "url" {
  type = string
}

data "http" "this" {
  url = var.url
  retry {
    attempts     = 5
    min_delay_ms = 1000
  }
}

output "status_code" {
  value = data.http.this.status_code
}

output "body" {
  value = data.http.this.response_body
}

output "headers" {
  value = data.http.this.response_headers
}
