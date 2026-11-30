# Test fixture: invokes the endpoint through the SageMaker runtime API of the local emulator.
terraform {
  required_providers {
    http = { source = "hashicorp/http", version = ">= 3.4" }
  }
}

variable "url" {
  type = string
}

variable "payload" {
  type = string
}

data "http" "this" {
  url          = var.url
  method       = "POST"
  request_body = var.payload
  request_headers = {
    Content-Type = "text/plain"
  }
  retry {
    attempts     = 10
    min_delay_ms = 2000
  }
}

output "status_code" {
  value = data.http.this.status_code
}

output "body" {
  value = data.http.this.response_body
}
