# gcp-model-serving

The Week 2 model gateway and its models on **Cloud Run**: one service, the gateway as the
ingress container and one llama.cpp server per model as sidecars (they share localhost).
Model files are read from a Cloud Storage bucket. Scales to zero; private (IAM invokers only,
plus the gateway's own key). The AWS version of the same stack is `envs/bos/staging-model`.

```hcl
module "serving" {
  source                = "../../../modules/gcp-model-serving"
  project_id            = "my-project"
  region                = "us-central1"
  name                  = "bos-model"
  service_account_email = module.sa.email
  gateway_image         = "us-central1-docker.pkg.dev/my-project/models/gateway@sha256:..."
  llama_image           = "us-central1-docker.pkg.dev/my-project/models/llama-server@sha256:..."
  model_bucket          = "my-project-models"
  models = {
    bos-finsent-ft   = { file = "ft.gguf", alias = "ft", cpu = 4, memory = "6Gi" }
    bos-finsent-base = { file = "base.gguf", alias = "base", cpu = 2, memory = "4Gi" }
  }
  gateway_key_hashes = "demo:<sha256 of the key>"
  invokers           = ["user:me@example.com"]
}
```
