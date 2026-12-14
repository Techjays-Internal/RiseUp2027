variable "project_id" {
  description = "GCP project."
  type        = string
}

variable "region" {
  description = "Cloud Run region."
  type        = string
}

variable "name" {
  description = "Service name, for example bos-model."
  type        = string
}

variable "service_account_email" {
  description = "Identity the service runs as: needs only read access to the model bucket."
  type        = string
}

variable "gateway_image" {
  description = "Gateway image by digest, in Artifact Registry (llmops/gateway)."
  type        = string
}

variable "llama_image" {
  description = "llama.cpp server image by digest, mirrored into Artifact Registry (Cloud Run can't pull from ghcr.io)."
  type        = string
}

variable "model_bucket" {
  description = "Bucket holding the model files named in var.models."
  type        = string
}

variable "models" {
  description = "Gateway route name -> file in the bucket, llama-server alias, vCPUs and memory. At most 7 vCPUs in total (the gateway takes 1 of Cloud Run's 8)."
  type = map(object({
    file   = string
    alias  = string
    cpu    = number
    memory = string
  }))

  validation {
    condition     = sum([for m in values(var.models) : m.cpu]) <= 7
    error_message = "Models may use at most 7 vCPUs together: Cloud Run allows 8 per instance and the gateway takes 1."
  }
}

variable "gateway_key_hashes" {
  description = "GATEWAY_KEYS for the gateway: client:sha256hex,... Hashes only; the keys stay with the clients."
  type        = string
}

variable "invokers" {
  description = "Members allowed to call the service (roles/run.invoker), for example user:someone@example.com. Never allUsers."
  type        = list(string)
  default     = []

  validation {
    condition     = !contains(var.invokers, "allUsers") && !contains(var.invokers, "allAuthenticatedUsers")
    error_message = "The model service is never public: name the people or service accounts that may call it."
  }
}

variable "min_instances" {
  description = "Instances kept warm. 0 between demos (nothing to pay while idle); 1 during one (a cold start reads 2 GB of models)."
  type        = number
  default     = 0
}

variable "max_instances" {
  description = "Upper bound on instances, which also caps spend."
  type        = number
  default     = 2
}

variable "labels" {
  description = "Labels for the service."
  type        = map(string)
  default     = {}
}
