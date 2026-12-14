# Test fixture: uploads a page to the origin bucket.
terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = ">= 6.0" }
  }
}

variable "bucket" {
  type = string
}

variable "body" {
  type = string
}

resource "aws_s3_object" "index" {
  bucket       = var.bucket
  key          = "index.html"
  content      = var.body
  content_type = "text/html"
}
