variable "name" {
  description = "Name prefix for the distribution and its policies."
  type        = string
}

variable "origin_type" {
  description = "Origin kind: \"s3\" (private bucket via Origin Access Control) or \"custom\" (load balancer, API or any HTTPS host)."
  type        = string
  default     = "s3"
  validation {
    condition     = contains(["s3", "custom"], var.origin_type)
    error_message = "origin_type must be \"s3\" or \"custom\"."
  }
}

variable "s3_bucket_regional_domain_name" {
  description = "Regional domain name of the origin bucket (module s3-bucket output bucket_regional_domain_name). Required when origin_type is s3."
  type        = string
  default     = null
}

variable "custom_origin_domain_name" {
  description = "Domain name of the custom origin (e.g. a load balancer DNS name). Required when origin_type is custom."
  type        = string
  default     = null
}

variable "custom_origin_protocol_policy" {
  description = "How CloudFront connects to a custom origin: https-only (default), match-viewer or http-only."
  type        = string
  default     = "https-only"
}

variable "custom_origin_http_port" {
  description = "HTTP port of the custom origin."
  type        = number
  default     = 80
}

variable "custom_origin_https_port" {
  description = "HTTPS port of the custom origin."
  type        = number
  default     = 443
}

variable "allowed_methods" {
  description = "Viewer methods allowed. Static sites need GET/HEAD/OPTIONS; APIs need all seven."
  type        = list(string)
  default     = ["GET", "HEAD", "OPTIONS"]
}

variable "forward_query_strings" {
  description = "Include query strings in the cache key and forward them to the origin."
  type        = bool
  default     = false
}

variable "default_root_object" {
  description = "Object returned for requests to the root URL."
  type        = string
  default     = "index.html"
}

variable "default_ttl" {
  description = "Default cache time in seconds."
  type        = number
  default     = 3600
}

variable "max_ttl" {
  description = "Maximum cache time in seconds."
  type        = number
  default     = 86400
}

variable "price_class" {
  description = "Edge locations used: PriceClass_100 (cheapest), PriceClass_200 or PriceClass_All."
  type        = string
  default     = "PriceClass_100"
}

variable "enable_ipv6" {
  description = "Serve viewers over IPv6."
  type        = bool
  default     = true
}

variable "aliases" {
  description = "Custom domain names (CNAMEs). Requires acm_certificate_arn."
  type        = list(string)
  default     = []
}

variable "acm_certificate_arn" {
  description = "ACM certificate (us-east-1) for custom domains. When set, viewers must use TLSv1.2_2021 or newer."
  type        = string
  default     = null
}

variable "web_acl_id" {
  description = "Optional WAF v2 web ACL ARN (CLOUDFRONT scope)."
  type        = string
  default     = null
}

variable "logging_bucket_domain_name" {
  description = "Optional S3 bucket domain name (bucket.s3.amazonaws.com) for standard access logs."
  type        = string
  default     = null
}

variable "geo_restriction_type" {
  description = "none, whitelist or blacklist."
  type        = string
  default     = "none"
}

variable "geo_restriction_locations" {
  description = "ISO 3166-1 alpha-2 country codes for geo restriction."
  type        = list(string)
  default     = []
}

variable "content_security_policy" {
  description = "Content-Security-Policy header value."
  type        = string
  default     = "default-src 'self'; object-src 'none'; frame-ancestors 'none'"
}

variable "comment" {
  description = "Distribution comment (defaults to name)."
  type        = string
  default     = ""
}

variable "tags" {
  description = "Tags applied to every taggable resource."
  type        = map(string)
  default     = {}
}
