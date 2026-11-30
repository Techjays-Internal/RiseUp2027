variable "name" {
  description = "API name."
  type        = string
}

variable "lambda_invoke_arn" {
  description = "Invoke ARN of the backing function (module lambda-function output invoke_arn)."
  type        = string
  default     = null
}

variable "lambda_function_name" {
  description = "Name of the backing function (module lambda-function output function_name)."
  type        = string
  default     = null
}

variable "routes" {
  description = "Route keys sent to the function, e.g. [\"GET /\", \"ANY /{proxy+}\"]."
  type        = list(string)
  default     = ["ANY /{proxy+}"]
}

variable "authorization_type" {
  description = "Route authorization: AWS_IAM (default, signed requests only), JWT, CUSTOM, or NONE for a deliberately public API."
  type        = string
  default     = "AWS_IAM"
  validation {
    condition     = contains(["AWS_IAM", "JWT", "CUSTOM", "NONE"], var.authorization_type)
    error_message = "authorization_type must be AWS_IAM, JWT, CUSTOM or NONE."
  }
}

variable "throttling_burst_limit" {
  description = "Default route burst limit."
  type        = number
  default     = 100
}

variable "throttling_rate_limit" {
  description = "Default route steady-state requests per second."
  type        = number
  default     = 50
}

variable "integration_timeout_ms" {
  description = "Integration timeout in milliseconds (max 30000)."
  type        = number
  default     = 29000
}

variable "log_retention_days" {
  description = "Access log retention in days."
  type        = number
  default     = 365
}

variable "kms_key_arn" {
  description = "Customer-managed KMS key for access logs (module kms-key output key_arn)."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}

variable "route_functions" {
  description = "Route key => Lambda function, for APIs with several functions: { \"GET /todos\" = { invoke_arn = module.list.invoke_arn, function_name = module.list.function_name } }."
  type        = map(object({ invoke_arn = string, function_name = string }))
  default     = {}
}
