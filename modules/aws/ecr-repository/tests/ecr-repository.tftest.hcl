# Integration test against the local emulator (AWS_ENDPOINT_URL=http://localhost:4566).
provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
}

run "repository" {
  command = apply

  variables {
    name         = "agc-ecr-test"
    force_delete = true
    tags         = { managed-by = "infra-pilot", test = "ecr-repository" }
  }

  assert {
    condition     = output.repository_name == "agc-ecr-test"
    error_message = "repository name is wrong"
  }
  assert {
    condition     = can(regex("agc-ecr-test$", output.repository_url))
    error_message = "repository URL does not end with the repository name"
  }
  assert {
    condition     = aws_ecr_repository.this.image_tag_mutability == "IMMUTABLE"
    error_message = "tags must be immutable"
  }
}
