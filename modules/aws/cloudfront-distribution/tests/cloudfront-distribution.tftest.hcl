# Applies against the local emulator (AWS_ENDPOINT_URL=http://localhost:4566), asserts, then destroys.
# Floci serves CloudFront viewer traffic at http://<id>.cloudfront.localhost.floci.io:4566, so this test
# fetches the page through the distribution (real content delivery through the private-origin path).
provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  s3_use_path_style           = true
}

run "kms" {
  module {
    source = "../kms-key"
  }
  variables {
    name = "agd-cloudfront"
  }
}

run "bucket" {
  state_key = "bucket"
  module {
    source = "../s3-bucket"
  }
  variables {
    name          = "agd-cf-site"
    kms_key_arn   = run.kms.key_arn
    force_destroy = true
  }
}

run "page" {
  module {
    source = "./tests/fixtures/site"
  }
  variables {
    bucket = run.bucket.bucket_name
    body   = "<h1>agd cloudfront ok</h1>"
  }
}

run "distribution" {
  variables {
    name                           = "agd-cf"
    origin_type                    = "s3"
    s3_bucket_regional_domain_name = run.bucket.bucket_regional_domain_name
    tags                           = { test = "agd" }
  }
  assert {
    condition     = length(output.distribution_id) > 0 && length(output.domain_name) > 0
    error_message = "distribution not created"
  }
  assert {
    condition     = output.oac_id != null
    error_message = "S3 origin must use Origin Access Control"
  }
  assert {
    condition     = aws_cloudfront_distribution.this.default_cache_behavior[0].viewer_protocol_policy == "redirect-to-https"
    error_message = "viewers must be redirected to HTTPS"
  }
}

# Grant the distribution read access to the private bucket (OAC bucket policy).
run "grant" {
  state_key = "bucket"
  module {
    source = "../s3-bucket"
  }
  variables {
    name                         = "agd-cf-site"
    kms_key_arn                  = run.kms.key_arn
    force_destroy                = true
    cloudfront_distribution_arns = [run.distribution.distribution_arn]
  }
}

run "viewer_request" {
  module {
    source = "./tests/fixtures/fetch"
  }
  variables {
    url = "http://${lower(run.distribution.distribution_id)}.cloudfront.localhost.floci.io:4566/index.html"
  }
  assert {
    condition     = output.status_code == 200 && strcontains(output.body, "agd cloudfront ok")
    error_message = "page not delivered through CloudFront"
  }
}
