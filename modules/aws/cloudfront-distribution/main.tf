locals {
  s3_origin     = var.origin_type == "s3"
  origin_id     = "${var.name}-origin"
  use_acm       = var.acm_certificate_arn != null
  geo_restricts = var.geo_restriction_type != "none"
}

# Origin Access Control: CloudFront signs requests to the private S3 bucket (no public bucket access).
resource "aws_cloudfront_origin_access_control" "this" {
  count                             = local.s3_origin ? 1 : 0
  name                              = "${var.name}-oac"
  description                       = "Origin access control for ${var.name}"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

# Cache policy owned by the module (managed policy IDs are not available everywhere, e.g. emulators).
resource "aws_cloudfront_cache_policy" "this" {
  name        = "${var.name}-cache"
  comment     = "Default cache policy for ${var.name}"
  default_ttl = var.default_ttl
  min_ttl     = 0
  max_ttl     = var.max_ttl

  parameters_in_cache_key_and_forwarded_to_origin {
    enable_accept_encoding_brotli = true
    enable_accept_encoding_gzip   = true
    cookies_config {
      cookie_behavior = "none"
    }
    headers_config {
      header_behavior = "none"
    }
    query_strings_config {
      query_string_behavior = var.forward_query_strings ? "all" : "none"
    }
  }
}

# Security headers on every response.
resource "aws_cloudfront_response_headers_policy" "this" {
  name    = "${var.name}-security-headers"
  comment = "Security headers for ${var.name}"

  security_headers_config {
    content_type_options {
      override = true
    }
    frame_options {
      frame_option = "DENY"
      override     = true
    }
    referrer_policy {
      referrer_policy = "strict-origin-when-cross-origin"
      override        = true
    }
    strict_transport_security {
      access_control_max_age_sec = 63072000
      include_subdomains         = true
      preload                    = true
      override                   = true
    }
    xss_protection {
      mode_block = true
      protection = true
      override   = true
    }
    content_security_policy {
      content_security_policy = var.content_security_policy
      override                = true
    }
  }
}

resource "aws_cloudfront_distribution" "this" {
  enabled             = true
  comment             = var.comment != "" ? var.comment : var.name
  default_root_object = var.default_root_object
  price_class         = var.price_class
  is_ipv6_enabled     = var.enable_ipv6
  aliases             = var.aliases
  web_acl_id          = var.web_acl_id
  http_version        = "http2and3"
  tags                = var.tags

  origin {
    origin_id                = local.origin_id
    domain_name              = local.s3_origin ? var.s3_bucket_regional_domain_name : var.custom_origin_domain_name
    origin_access_control_id = local.s3_origin ? aws_cloudfront_origin_access_control.this[0].id : null

    dynamic "custom_origin_config" {
      for_each = local.s3_origin ? [] : [1]
      content {
        http_port              = var.custom_origin_http_port
        https_port             = var.custom_origin_https_port
        origin_protocol_policy = var.custom_origin_protocol_policy
        origin_ssl_protocols   = ["TLSv1.2"]
      }
    }
  }

  default_cache_behavior {
    target_origin_id           = local.origin_id
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = var.allowed_methods
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = aws_cloudfront_cache_policy.this.id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.this.id
  }

  dynamic "logging_config" {
    for_each = var.logging_bucket_domain_name == null ? [] : [1]
    content {
      bucket          = var.logging_bucket_domain_name
      prefix          = "${var.name}/"
      include_cookies = false
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = var.geo_restriction_type
      locations        = local.geo_restricts ? var.geo_restriction_locations : []
    }
  }

  # TLSv1.2_2021 needs a custom certificate; the default *.cloudfront.net certificate is used otherwise.
  viewer_certificate {
    acm_certificate_arn            = var.acm_certificate_arn
    ssl_support_method             = local.use_acm ? "sni-only" : null
    minimum_protocol_version       = local.use_acm ? "TLSv1.2_2021" : "TLSv1"
    cloudfront_default_certificate = !local.use_acm
  }
}
